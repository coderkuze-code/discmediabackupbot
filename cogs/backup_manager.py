
import shutil
import logging

from pathlib import Path

from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP")


class BackupManager:

    def __init__(self, database):
        self.db = database

    async def list_backups(self, guild_id=None):

        if guild_id is None:
            return await self.db.fetch_all(
                """
                SELECT *
                FROM backups
                ORDER BY created_at DESC
                """
            )

        return await self.db.fetch_all(
            """
            SELECT *
            FROM backups
            WHERE guild_id = ?
            ORDER BY created_at DESC
            """,
            (str(guild_id),)
        )

    async def get_backup(self, backup_id):

        return await self.db.fetch_one(
            """
            SELECT *
            FROM backups
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

    async def get_backup_statistics(self, backup_id):

        backup = await self.get_backup(backup_id)

        if not backup:
            return None

        channels = await self.db.fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM channels
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        messages = await self.db.fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM messages
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        attachments = await self.db.fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM attachments
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        return {
            "backup": backup,
            "channels": channels["total"],
            "messages": messages["total"],
            "attachments": attachments["total"]
        }

    async def delete_backup(self, backup_id):

        backup = await self.get_backup(backup_id)

        if not backup:
            return False

        if backup["status"] == "running":
            raise ValueError("Cannot delete a running backup.")

        backup_path = BACKUP_DIR / backup_id

        if backup_path.exists():
            if backup_path.resolve().parent != BACKUP_DIR.resolve():
                raise ValueError("Invalid backup directory.")

            shutil.rmtree(backup_path)

        await self.db.execute(
            """
            DELETE FROM backups
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        logger.info("Deleted backup: %s", backup_id)

        return True
