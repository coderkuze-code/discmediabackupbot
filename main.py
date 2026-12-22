
import asyncio
import logging
import discord

from discord.ext import commands

from config import DISCORD_TOKEN, PREFIX, validate_config
from database import Database


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.FileHandler("eclipse.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("ECLIPSE_BACKUP")


class EclipseBackup(commands.Bot):

    def __init__(self):
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.messages = True
        intents.message_content = True

        super().__init__(
            command_prefix=PREFIX,
            intents=intents,
            help_command=None
        )

        self.db = Database()

    async def setup_hook(self):
        await self.db.connect()
        logger.info("Database connected")

        await self.load_extension("cogs.backup")
        await self.load_extension("cogs.restore")

        logger.info("Backup and restore extensions loaded")

        synced = await self.tree.sync()
        logger.info("Synced %s slash commands", len(synced))

    async def on_ready(self):
        logger.info("ECLIPSE BACKUP ONLINE")
        logger.info("Bot: %s", self.user)
        logger.info("Servers: %s", len(self.guilds))

        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Server backups"
            )
        )

    async def close(self):
        if self.db.connection:
            await self.db.close()

        await super().close()


async def main():
    validate_config()

    bot = EclipseBackup()

    try:
        await bot.start(DISCORD_TOKEN)
    except discord.LoginFailure:
        logger.error("Invalid Discord token")
    except Exception:
        logger.exception("Application error")
    finally:
        if not bot.is_closed():
            await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
