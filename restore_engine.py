
import json
import logging
from pathlib import Path

import discord

from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP.RESTORE")


class RestoreEngine:

    def __init__(self, bot):
        self.bot = bot

    async def restore(self, backup_id, guild):
        backup = await self.bot.db.fetch_one(
            "SELECT * FROM backups WHERE backup_id = ?",
            (backup_id,)
        )

        if not backup:
            raise ValueError("Backup not found.")

        if backup["status"] != "completed":
            raise ValueError("This backup is not completed.")

        backup_path = (BACKUP_DIR / backup_id).resolve()

        if backup_path.parent != BACKUP_DIR.resolve():
            raise ValueError("Invalid backup path.")

        if not backup_path.exists():
            raise FileNotFoundError("Backup files are missing.")

        cursor = await self.bot.db.execute(
            """
            INSERT INTO restore_jobs
            (backup_id, target_guild_id, status, started_at)
            VALUES (?, ?, 'running', CURRENT_TIMESTAMP)
            """,
            (backup_id, str(guild.id))
        )

        job_id = cursor.lastrowid

        categories = await self.bot.db.fetch_all(
            """
            SELECT * FROM categories
            WHERE backup_id = ?
            ORDER BY position ASC
            """,
            (backup_id,)
        )

        channels = await self.bot.db.fetch_all(
            """
            SELECT * FROM channels
            WHERE backup_id = ?
            ORDER BY position ASC
            """,
            (backup_id,)
        )

        category_map = {}
        channel_map = {}
        message_map = {}

        stats = {
            "categories": 0,
            "channels": 0,
            "messages": 0,
            "attachments": 0,
            "failed": 0,
            "skipped": 0
        }

        try:
            for category in categories:
                try:
                    created = await guild.create_category(
                        name=category["name"],
                        position=category["position"],
                        reason=f"ECLIPSE BACKUP restore {backup_id}"
                    )

                    category_map[str(category["original_id"])] = created
                    stats["categories"] += 1

                except Exception:
                    logger.exception(
                        "Could not restore category %s",
                        category["name"]
                    )
                    stats["failed"] += 1

            for channel in channels:
                try:
                    category_id = channel["category_id"]
                    category = category_map.get(str(category_id))

                    channel_type = channel["channel_type"]
                    name = channel["name"]

                    if channel_type in ("text", "news"):
                        created = await guild.create_text_channel(
                            name=name,
                            category=category,
                            topic=channel["topic"],
                            nsfw=bool(channel["nsfw"]),
                            reason=f"ECLIPSE BACKUP restore {backup_id}"
                        )

                    elif channel_type == "voice":
                        created = await guild.create_voice_channel(
                            name=name,
                            category=category,
                            reason=f"ECLIPSE BACKUP restore {backup_id}"
                        )

                    elif channel_type == "stage_voice":
                        created = await guild.create_stage_channel(
                            name=name,
                            category=category,
                            reason=f"ECLIPSE BACKUP restore {backup_id}"
                        )

                    else:
                        logger.warning(
                            "Skipping unsupported channel type: %s",
                            channel_type
                        )
                        stats["skipped"] += 1
                        continue

                    channel_map[str(channel["original_id"])] = created
                    stats["channels"] += 1

                except Exception:
                    logger.exception(
                        "Could not restore channel %s",
                        channel["name"]
                    )
                    stats["failed"] += 1

            for channel in channels:
                original_channel_id = str(channel["original_id"])
                target_channel = channel_map.get(original_channel_id)

                if not target_channel:
                    continue

                if not isinstance(
                    target_channel,
                    discord.TextChannel
                ):
                    continue

                messages = await self.bot.db.fetch_all(
                    """
                    SELECT * FROM messages
                    WHERE backup_id = ?
                    AND channel_id = ?
                    ORDER BY created_at ASC, id ASC
                    """,
                    (backup_id, channel["id"])
                )

                for message in messages:
                    try:
                        content = message["content"] or ""
                        author_name = message["author_name"] or "Unknown"
                        created_at = message["created_at"] or "Unknown time"

                        prefix = (
                            f"**{author_name}** "
                            f"({created_at})\n"
                        )

                        formatted = prefix + content

                        attachment_data = json.loads(
                            message["attachments"] or "[]"
                        )

                        embed_data = json.loads(
                            message["embeds"] or "[]"
                        )

                        files = []

                        for attachment in attachment_data:
                            local_path = attachment.get("local_path")

                            if not local_path:
                                continue

                            file_path = (BACKUP_DIR / local_path).resolve()

                            if not file_path.is_relative_to(backup_path):
                                stats["failed"] += 1
                                continue

                            if not file_path.is_file():
                                stats["failed"] += 1
                                continue

                            try:
                                files.append(
                                    discord.File(
                                        str(file_path),
                                        filename=attachment.get(
                                            "filename",
                                            file_path.name
                                        )
                                    )
                                )
                            except Exception:
                                stats["failed"] += 1

                        embeds = []

                        for embed in embed_data[:10]:
                            try:
                                embeds.append(
                                    discord.Embed.from_dict(embed)
                                )
                            except Exception:
                                stats["failed"] += 1

                        reference = None
                        reference_id = message["reference_message_id"]

                        if reference_id:
                            restored_reference = message_map.get(
                                str(reference_id)
                            )

                            if restored_reference:
                                reference = restored_reference

                        try:
                            if len(formatted) > 2000:
                                formatted = formatted[:1990] + "..."

                            sent = await target_channel.send(
                                content=formatted or "[Empty message]",
                                files=files[:10],
                                embeds=embeds,
                                reference=reference,
                                mention_author=False,
                                allowed_mentions=discord.AllowedMentions.none()
                            )

                            message_map[
                                str(message["original_message_id"])
                            ] = sent.id

                            stats["messages"] += 1
                            stats["attachments"] += min(len(files), 10)

                            for extra_file in files[10:]:
                                try:
                                    extra_sent = await target_channel.send(
                                        content=(
                                            f"Additional attachment from "
                                            f"{author_name}'s message"
                                        ),
                                        file=extra_file,
                                        allowed_mentions=discord.AllowedMentions.none()
                                    )
                                    stats["attachments"] += 1
                                except Exception:
                                    stats["failed"] += 1
                                finally:
                                    extra_file.close()

                        except Exception:
                            logger.exception(
                                "Could not restore message %s",
                                message["original_message_id"]
                            )
                            stats["failed"] += 1

                        finally:
                            for file in files[:10]:
                                file.close()

                    except Exception:
                        logger.exception("Message restoration error")
                        stats["failed"] += 1

            await self.bot.db.execute(
                """
                UPDATE restore_jobs
                SET status = 'completed',
                    completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (job_id,)
            )

            return stats

        except Exception:
            await self.bot.db.execute(
                """
                UPDATE restore_jobs
                SET status = 'failed',
                    completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (job_id,)
            )
            raise
