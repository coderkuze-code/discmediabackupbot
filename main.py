
import asyncio
import logging
import discord

from discord.ext import commands

from config import (
    DISCORD_TOKEN,
    PREFIX,
    validate_config
)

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
        self.extensions_loaded = False

    async def setup_hook(self):
        await self.db.connect()

        logger.info("Database connected successfully")

        await self.load_extension("cogs.backup")
        await self.load_extension("cogs.backup_manager")

        logger.info("All extensions loaded")

        self.extensions_loaded = True

        synced = await self.tree.sync()

        logger.info(
            "Successfully synchronized %s slash commands",
            len(synced)
        )

    async def on_ready(self):
        logger.info("===================================")
        logger.info("ECLIPSE BACKUP ONLINE")
        logger.info("Bot: %s", self.user)
        logger.info("Bot ID: %s", self.user.id)
        logger.info("Servers: %s", len(self.guilds))
        logger.info("===================================")

        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Server backups | /backup"
            )
        )

    async def on_guild_join(self, guild):
        logger.info("Joined server: %s (%s)", guild.name, guild.id)

    async def on_guild_remove(self, guild):
        logger.info("Removed from server: %s (%s)", guild.name, guild.id)

    async def close(self):
        logger.info("Shutting down ECLIPSE BACKUP")

        await self.db.close()

        await super().close()


async def main():
    validate_config()

    bot = EclipseBackup()

    try:
        await bot.start(DISCORD_TOKEN)

    except discord.LoginFailure:
        logger.error("Invalid Discord bot token")

    except KeyboardInterrupt:
        logger.info("Shutdown requested")

    except Exception:
        logger.exception("Bot encountered an unexpected error")

    finally:
        if not bot.is_closed():
            await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
