
import aiosqlite

from config import DATABASE_PATH


class Database:

    def __init__(self):
        self.connection = None

    async def connect(self):
        self.connection = await aiosqlite.connect(DATABASE_PATH)
        self.connection.row_factory = aiosqlite.Row

        await self.connection.execute("PRAGMA foreign_keys = ON")
        await self.connection.execute("PRAGMA journal_mode = WAL")

        await self.create_tables()

    async def create_tables(self):
        await self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS backups (
                backup_id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                guild_name TEXT NOT NULL,
                created_at TEXT,
                status TEXT NOT NULL,
                total_channels INTEGER DEFAULT 0,
                total_messages INTEGER DEFAULT 0,
                total_attachments INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                original_id TEXT NOT NULL,
                name TEXT NOT NULL,
                position INTEGER,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                original_id TEXT NOT NULL,
                category_id TEXT,
                name TEXT NOT NULL,
                channel_type TEXT NOT NULL,
                position INTEGER,
                topic TEXT,
                nsfw INTEGER DEFAULT 0,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                channel_id INTEGER NOT NULL,
                original_message_id TEXT NOT NULL,
                author_id TEXT,
                author_name TEXT,
                content TEXT,
                created_at TEXT,
                edited_at TEXT,
                reference_message_id TEXT,
                attachments TEXT,
                embeds TEXT,
                message_type TEXT,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE,
                FOREIGN KEY (channel_id)
                    REFERENCES channels(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                original_message_id TEXT NOT NULL,
                filename TEXT,
                local_path TEXT,
                content_type TEXT,
                size INTEGER,
                original_url TEXT,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS restore_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                target_guild_id TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                original_role_id TEXT NOT NULL,
                name TEXT NOT NULL,
                permissions INTEGER NOT NULL,
                colour INTEGER DEFAULT 0,
                hoist INTEGER DEFAULT 0,
                mentionable INTEGER DEFAULT 0,
                position INTEGER DEFAULT 0,
                managed INTEGER DEFAULT 0,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS channel_overwrites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                original_channel_id TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_original_id TEXT NOT NULL,
                allow_permissions INTEGER NOT NULL,
                deny_permissions INTEGER NOT NULL,
                FOREIGN KEY (backup_id)
                    REFERENCES backups(backup_id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_backups_guild
            ON backups(guild_id);

            CREATE INDEX IF NOT EXISTS idx_channels_backup
            ON channels(backup_id);

            CREATE INDEX IF NOT EXISTS idx_messages_backup
            ON messages(backup_id);

            CREATE INDEX IF NOT EXISTS idx_messages_channel
            ON messages(channel_id);

            CREATE INDEX IF NOT EXISTS idx_attachments_backup
            ON attachments(backup_id);

            CREATE INDEX IF NOT EXISTS idx_roles_backup
            ON roles(backup_id);

            CREATE INDEX IF NOT EXISTS idx_overwrites_backup
            ON channel_overwrites(backup_id);
            """
        )

        await self.connection.commit()

    async def execute(self, query, parameters=()):
        cursor = await self.connection.execute(query, parameters)
        await self.connection.commit()
        return cursor

    async def fetch_one(self, query, parameters=()):
        cursor = await self.connection.execute(query, parameters)
        return await cursor.fetchone()

    async def fetch_all(self, query, parameters=()):
        cursor = await self.connection.execute(query, parameters)
        return await cursor.fetchall()

    async def close(self):
        if self.connection:
            await self.connection.close()
            self.connection = None
