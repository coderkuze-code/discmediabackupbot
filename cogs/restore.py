
import asyncio
import json
import logging
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP")


class RestoreCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.active_restores = set()

    restore_group = app_commands.Group(
        name="restore",
        description="Restore Discord server backups"
    )

    @restore_group.command(
        name="load",
        description="Restore a complete server backup"
    )
    @app_commands.guild_only()
    @app_commands.describe(
        backup_id="The backup ID you want to restore"
    )
    async def load_backup(
        self,
        interaction: discord.Interaction,
        backup_id: str
    ):

        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "Administrator permissions required.",
                ephemeral=True
            )
            return

        guild = interaction.guild

        if guild.id in self.active_restores:
            await interaction.response.send_message(
                "A restore is already running in this server.",
                ephemeral=True
            )
            return

        backup = await self.bot.db.fetch_one(
            """
            SELECT *
            FROM backups
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        if not backup:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        if backup["status"] != "completed":
            await interaction.response.send_message(
                "This backup is not complete and cannot be restored.",
                ephemeral=True
            )
            return

        channels = await self.bot.db.fetch_all(
            """
            SELECT *
            FROM channels
            WHERE backup_id = ?
            ORDER BY position ASC
            """,
            (backup_id,)
        )

        categories = await self.bot.db.fetch_all(
            """
            SELECT *
            FROM categories
            WHERE backup_id = ?
            ORDER BY position ASC
            """,
            (backup_id,)
        )

        if not channels:
            await interaction.response.send_message(
                "This backup contains no channels.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        self.active_restores.add(guild.id)

        category_map = {}
        channel_map = {}
        message_map = {}

        restored_messages = 0
        restored_media = 0
        failed_messages = 0

        backup_path = BACKUP_DIR / backup_id

        try:
            await self.bot.db.execute(
                """
                INSERT INTO restore_jobs (
                    backup_id,
                    target_guild_id,
                    status,
                    started_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    backup_id,
                    str(guild.id),
                    "running",
                    discord.utils.utcnow().isoformat()
                )
            )

            for category in categories:

                new_category = await guild.create_category(
                    name=category["name"],
                    position=category["position"],
                    reason="ECLIPSE BACKUP restoration"
                )

                category_map[category["original_id"]] = new_category

            for channel in channels:

                if channel["channel_type"] not in (
                    "TextChannel",
                    "NewsChannel"
                ):
                    continue

                category = category_map.get(
                    channel["category_id"]
                )

                new_channel = await guild.create_text_channel(
                    name=channel["name"],
                    category=category,
                    topic=channel["topic"],
                    nsfw=bool(channel["nsfw"]),
                    reason="ECLIPSE BACKUP restoration"
                )

                channel_map[channel["original_id"]] = new_channel

            for channel in channels:

                if channel["original_id"] not in channel_map:
                    continue

                target_channel = channel_map[
                    channel["original_id"]
                ]

                messages = await self.bot.db.fetch_all(
                    """
                    SELECT *
                    FROM messages
                    WHERE backup_id = ?
                    AND channel_id = ?
                    ORDER BY created_at ASC, id ASC
                    """,
                    (backup_id, channel["original_id"])
                )

                for message in messages:

                    content = message["content"] or ""

                    author_name = message["author_name"]

                    timestamp = message["created_at"]

                    header = (
                        f"**{author_name}** "
                        f"· <t:{int(discord.utils.parse_time(timestamp).timestamp())}:f>"
                    )

                    formatted_content = (
                        f"{header}\n{content}"
                        if content
                        else header
                    )

                    reference = None

                    reference_id = message["reference_message_id"]

                    if reference_id:
                        restored_reference = message_map.get(
                            reference_id
                        )

                        if restored_reference:
                            reference = discord.MessageReference(
                                message_id=restored_reference.id,
                                channel_id=target_channel.id,
                                guild_id=guild.id
                            )

                    attachment_data = json.loads(
                        message["attachments"] or "[]"
                    )

                    files = []

                    for attachment in attachment_data:

                        local_path = attachment.get("local_path")

                        if not local_path:
                            continue

                        file_path = BACKUP_DIR / local_path

                        if not file_path.is_file():
                            logger.warning(
                                "Missing media file: %s",
                                file_path
                            )
                            continue

                        try:
                            files.append(
                                discord.File(
                                    str(file_path),
                                    filename=attachment["filename"]
                                )
                            )

                        except Exception:
                            logger.exception(
                                "Could not prepare attachment"
                            )

                    try:
                        chunks = [
                            formatted_content[i:i + 1900]
                            for i in range(
                                0,
                                len(formatted_content),
                                1900
                            )
                        ]

                        if not chunks:
                            chunks = ["[Empty message]"]

                        sent_message = None

                        for index, chunk in enumerate(chunks):

                            current_files = files if index == 0 else []

                            try:
                                sent_message = await target_channel.send(
                                    content=chunk,
                                    files=current_files,
                                    reference=(
                                        reference
                                        if index == 0
                                        else None
                                    ),
                                    mention_author=False,
                                    allowed_mentions=discord.AllowedMentions.none()
                                )

                                if index == 0:
                                    restored_media += len(current_files)

                            except discord.HTTPException:
                                failed_messages += 1
                                logger.exception(
                                    "Failed restoring message %s",
                                    message["original_message_id"]
                                )
                                break

                            if index < len(chunks) - 1:
                                await asyncio.sleep(0.5)

                        if sent_message:
                            message_map[
                                message["original_message_id"]
                            ] = sent_message

                            restored_messages += 1

                    finally:
                        for file in files:
                            if not file.fp.closed:
                                file.close()

                    await asyncio.sleep(0.3)

            await self.bot.db.execute(
                """
                UPDATE restore_jobs
                SET status = ?,
                    completed_at = ?
                WHERE id = (
                    SELECT MAX(id)
                    FROM restore_jobs
                    WHERE backup_id = ?
                    AND target_guild_id = ?
                )
                """,
                (
                    "completed",
                    discord.utils.utcnow().isoformat(),
                    backup_id,
                    str(guild.id)
                )
            )

            await interaction.followup.send(
                "**ECLIPSE RESTORE COMPLETED**\n\n"
                f"Destination: `{guild.name}`\n"
                f"Backup ID: `{backup_id}`\n"
                f"Channels created: `{len(channel_map)}`\n"
                f"Messages restored: `{restored_messages}`\n"
                f"Media restored: `{restored_media}`\n"
                f"Failed messages: `{failed_messages}`",
                ephemeral=True
            )

        except Exception:

            logger.exception(
                "Restore failed for backup %s",
                backup_id
            )

            await interaction.followup.send(
                "**RESTORE FAILED**\n"
                f"Backup ID: `{backup_id}`\n"
                "Check eclipse.log for details.",
                ephemeral=True
            )

        finally:
            self.active_restores.discard(guild.id)


async def setup(bot):
    await bot.add_cog(RestoreCog(bot))
