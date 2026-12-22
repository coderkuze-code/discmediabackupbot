
import json
import logging
import uuid
from pathlib import Path

import discord

from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP.ENGINE")


class BackupEngine:

    def __init__(self, bot):
        self.bot = bot

    async def create_backup(self, guild):
        backup_id = uuid.uuid4().hex[:12]
        backup_path = BACKUP_DIR / backup_id
        media_path = backup_path / "media"

        backup_path.mkdir(parents=True, exist_ok=True)
        media_path.mkdir(parents=True, exist_ok=True)

        stats = {
            "categories": 0,
            "channels": 0,
            "messages": 0,
            "attachments": 0,
            "roles": 0,
            "overwrites": 0,
            "failed": 0
        }

        await self.bot.db.execute(
            """
            INSERT INTO backups (
                backup_id, guild_id, guild_name, created_at,
                status, total_channels, total_messages,
                total_attachments
            )
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, 'running', 0, 0, 0)
            """,
            (backup_id, str(guild.id), guild.name)
        )

        try:
            for role in guild.roles:
                if role.is_default() or role.managed:
                    continue

                try:
                    await self.bot.db.execute(
                        """
                        INSERT INTO roles (
                            backup_id, original_role_id, name,
                            permissions, colour, hoist,
                            mentionable, position, managed
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            backup_id,
                            str(role.id),
                            role.name,
                            role.permissions.value,
                            role.colour.value,
                            int(role.hoist),
                            int(role.mentionable),
                            role.position,
                            int(role.managed)
                        )
                    )
                    stats["roles"] += 1

                except Exception:
                    logger.exception("Role backup failed: %s", role.name)
                    stats["failed"] += 1

            category_map = {}

            for category in sorted(
                guild.categories,
                key=lambda item: item.position
            ):
                cursor = await self.bot.db.execute(
                    """
                    INSERT INTO categories (
                        backup_id, original_id, name, position
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        backup_id,
                        str(category.id),
                        category.name,
                        category.position
                    )
                )

                category_map[category.id] = cursor.lastrowid
                stats["categories"] += 1

            for channel in sorted(
                guild.channels,
                key=lambda item: item.position
            ):
                category_id = (
                    str(channel.category.id)
                    if channel.category else None
                )

                cursor = await self.bot.db.execute(
                    """
                    INSERT INTO channels (
                        backup_id, original_id, category_id,
                        name, channel_type, position, topic, nsfw
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        backup_id,
                        str(channel.id),
                        category_id,
                        channel.name,
                        channel.type.name,
                        channel.position,
                        getattr(channel, "topic", None),
                        int(getattr(channel, "nsfw", False))
                    )
                )

                channel_record_id = cursor.lastrowid
                stats["channels"] += 1

                for target, overwrite in channel.overwrites.items():
                    try:
                        allow, deny = overwrite.pair()

                        if isinstance(target, discord.Role):
                            target_type = "role"
                        elif isinstance(target, discord.Member):
                            target_type = "member"
                        else:
                            continue

                        await self.bot.db.execute(
                            """
                            INSERT INTO channel_overwrites (
                                backup_id, original_channel_id,
                                target_type, target_original_id,
                                allow_permissions, deny_permissions
                            )
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                backup_id,
                                str(channel.id),
                                target_type,
                                str(target.id),
                                allow.value,
                                deny.value
                            )
                        )

                        stats["overwrites"] += 1

                    except Exception:
                        logger.exception(
                            "Permission backup failed in %s",
                            channel.name
                        )
                        stats["failed"] += 1

                if not isinstance(
                    channel,
                    (discord.TextChannel, discord.NewsChannel)
                ):
                    continue

                channel_media_path = media_path / str(channel.id)
                channel_media_path.mkdir(
                    parents=True,
                    exist_ok=True
                )

                async for message in channel.history(
                    limit=None,
                    oldest_first=True
                ):
                    attachments = []

                    for attachment in message.attachments:
                        try:
                            safe_name = Path(attachment.filename).name
                            filename = (
                                f"{message.id}_{uuid.uuid4().hex[:8]}_"
                                f"{safe_name}"
                            )

                            file_path = channel_media_path / filename

                            await attachment.save(
                                file_path,
                                use_cached=True
                            )

                            relative_path = file_path.relative_to(
                                BACKUP_DIR
                            ).as_posix()

                            attachment_data = {
                                "filename": attachment.filename,
                                "local_path": relative_path,
                                "content_type": attachment.content_type,
                                "size": attachment.size,
                                "original_url": attachment.url
                            }

                            attachments.append(attachment_data)

                            await self.bot.db.execute(
                                """
                                INSERT INTO attachments (
                                    backup_id, original_message_id,
                                    filename, local_path, content_type,
                                    size, original_url
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    backup_id,
                                    str(message.id),
                                    attachment.filename,
                                    str(file_path),
                                    attachment.content_type,
                                    attachment.size,
                                    attachment.url
                                )
                            )

                            stats["attachments"] += 1

                        except Exception:
                            logger.exception(
                                "Attachment download failed: %s",
                                attachment.filename
                            )
                            stats["failed"] += 1

                    embeds = []

                    for embed in message.embeds:
                        try:
                            embeds.append(embed.to_dict())
                        except Exception:
                            stats["failed"] += 1

                    reference_message_id = None

                    if message.reference and message.reference.message_id:
                        reference_message_id = str(
                            message.reference.message_id
                        )

                    await self.bot.db.execute(
                        """
                        INSERT INTO messages (
                            backup_id, channel_id, original_message_id,
                            author_id, author_name, content, created_at,
                            edited_at, reference_message_id, attachments,
                            embeds, message_type
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            backup_id,
                            channel_record_id,
                            str(message.id),
                            str(message.author.id),
                            str(message.author),
                            message.content,
                            message.created_at.isoformat(),
                            (
                                message.edited_at.isoformat()
                                if message.edited_at else None
                            ),
                            reference_message_id,
                            json.dumps(attachments),
                            json.dumps(embeds),
                            str(message.type)
                        )
                    )

                    stats["messages"] += 1

            await self.bot.db.execute(
                """
                UPDATE backups
                SET status = 'completed',
                    total_channels = ?,
                    total_messages = ?,
                    total_attachments = ?
                WHERE backup_id = ?
                """,
                (
                    stats["channels"],
                    stats["messages"],
                    stats["attachments"],
                    backup_id
                )
            )

            return {
                "backup_id": backup_id,
                **stats
            }

        except Exception:
            logger.exception("Backup creation failed")

            await self.bot.db.execute(
                """
                UPDATE backups
                SET status = 'failed',
                    total_channels = ?,
                    total_messages = ?,
                    total_attachments = ?
                WHERE backup_id = ?
                """,
                (
                    stats["channels"],
                    stats["messages"],
                    stats["attachments"],
                    backup_id
                )
            )

            raise
