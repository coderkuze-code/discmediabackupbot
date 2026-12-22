
import logging
import discord

from discord import app_commands
from discord.ext import commands

from backup_manager import BackupManager
from backup_engine import BackupEngine
from restore_engine import RestoreEngine
from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP.COMMANDS")


class BackupCommands(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.manager = BackupManager(bot.db)
        self.backup_engine = BackupEngine(bot)
        self.restore_engine = RestoreEngine(bot)
        self.active_backups = set()
        self.active_restores = set()

    backup = app_commands.Group(
        name="backup",
        description="Manage Discord server backups"
    )

    @backup.command(name="create", description="Create a complete server backup")
    @app_commands.checks.has_permissions(administrator=True)
    async def create_backup(self, interaction: discord.Interaction):
        guild_id = str(interaction.guild.id)

        if guild_id in self.active_backups:
            await interaction.response.send_message(
                "A backup is already running for this server.",
                ephemeral=True
            )
            return

        self.active_backups.add(guild_id)

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            result = await self.backup_engine.create_backup(
                interaction.guild
            )

            embed = discord.Embed(
                title="Backup Created Successfully",
                color=discord.Color.green()
            )

            embed.add_field(
                name="Backup ID",
                value=f"`{result['backup_id']}`",
                inline=False
            )

            embed.add_field(
                name="Channels",
                value=str(result["channels"]),
                inline=True
            )

            embed.add_field(
                name="Messages",
                value=str(result["messages"]),
                inline=True
            )

            embed.add_field(
                name="Attachments",
                value=str(result["attachments"]),
                inline=True
            )

            embed.add_field(
                name="Failed items",
                value=str(result["failed"]),
                inline=True
            )

            await interaction.followup.send(
                embed=embed,
                ephemeral=True
            )

        except Exception:
            logger.exception("Backup command failed")

            await interaction.followup.send(
                "Backup creation failed. Check the bot logs for details.",
                ephemeral=True
            )

        finally:
            self.active_backups.discard(guild_id)

    @backup.command(name="list", description="List available backups")
    @app_commands.checks.has_permissions(administrator=True)
    async def list_backups(self, interaction: discord.Interaction):
        backups = await self.manager.list_backups(
            str(interaction.guild.id)
        )

        if not backups:
            await interaction.response.send_message(
                "No backups found for this server.",
                ephemeral=True
            )
            return

        lines = []

        for item in backups[:20]:
            lines.append(
                f"**{item['backup_id']}** — "
                f"{item['created_at']} — "
                f"{item['status']}"
            )

        embed = discord.Embed(
            title="ECLIPSE BACKUP",
            description="\n".join(lines),
            color=discord.Color.blurple()
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @backup.command(name="info", description="View backup information")
    @app_commands.checks.has_permissions(administrator=True)
    async def backup_info(
        self,
        interaction: discord.Interaction,
        backup_id: str
    ):
        item = await self.manager.get_backup(backup_id)

        if not item or str(item["guild_id"]) != str(interaction.guild.id):
            await interaction.response.send_message(
                "Backup not found in this server.",
                ephemeral=True
            )
            return

        stats = await self.manager.get_backup_statistics(backup_id)

        embed = discord.Embed(
            title="Backup Information",
            color=discord.Color.blurple()
        )

        embed.add_field(name="Backup ID", value=backup_id, inline=False)
        embed.add_field(name="Server", value=item["guild_name"], inline=True)
        embed.add_field(name="Status", value=item["status"], inline=True)
        embed.add_field(
            name="Channels",
            value=str(stats.get("channels", 0)),
            inline=True
        )
        embed.add_field(
            name="Messages",
            value=str(stats.get("messages", 0)),
            inline=True
        )
        embed.add_field(
            name="Attachments",
            value=str(stats.get("attachments", 0)),
            inline=True
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @backup.command(name="delete", description="Delete a backup")
    @app_commands.checks.has_permissions(administrator=True)
    async def delete_backup(
        self,
        interaction: discord.Interaction,
        backup_id: str
    ):
        item = await self.manager.get_backup(backup_id)

        if not item or str(item["guild_id"]) != str(interaction.guild.id):
            await interaction.response.send_message(
                "Backup not found in this server.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        try:
            await self.manager.delete_backup(backup_id)

            await interaction.followup.send(
                "Backup deleted successfully.",
                ephemeral=True
            )

        except Exception:
            logger.exception("Backup deletion failed")

            await interaction.followup.send(
                "Could not delete this backup. Check the bot logs.",
                ephemeral=True
            )

    @backup.command(name="load", description="Restore a backup into this server")
    @app_commands.checks.has_permissions(administrator=True)
    async def load_backup(
        self,
        interaction: discord.Interaction,
        backup_id: str
    ):
        if backup_id in self.active_restores:
            await interaction.response.send_message(
                "This backup is already being restored.",
                ephemeral=True
            )
            return

        item = await self.manager.get_backup(backup_id)

        if not item:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        if item["status"] != "completed":
            await interaction.response.send_message(
                "Only completed backups can be restored.",
                ephemeral=True
            )
            return

        backup_path = (BACKUP_DIR / backup_id).resolve()

        if backup_path.parent != BACKUP_DIR.resolve() or not backup_path.exists():
            await interaction.response.send_message(
                "Backup files are missing or invalid.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        self.active_restores.add(backup_id)

        try:
            stats = await self.restore_engine.restore(
                backup_id,
                interaction.guild
            )

            result = discord.Embed(
                title="Backup Restoration Finished",
                color=discord.Color.green()
            )

            for name in (
                "categories",
                "channels",
                "messages",
                "attachments",
                "failed",
                "skipped"
            ):
                result.add_field(
                    name=name.capitalize(),
                    value=str(stats[name]),
                    inline=True
                )

            await interaction.followup.send(
                embed=result,
                ephemeral=True
            )

        except Exception:
            logger.exception("Restore operation failed")

            await interaction.followup.send(
                "Restoration failed. Check the bot logs. Some channels or messages may already have been created.",
                ephemeral=True
            )

        finally:
            self.active_restores.discard(backup_id)


async def setup(bot):
    await bot.add_cog(BackupCommands(bot))
