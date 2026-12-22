
import discord
import logging

from discord import app_commands
from discord.ext import commands

from backup_manager import BackupManager
from config import BACKUP_DIR


logger = logging.getLogger("ECLIPSE_BACKUP")


class BackupCommands(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.manager = BackupManager(bot.db)
        self.active_restores = set()

    backup_group = app_commands.Group(
        name="backup",
        description="ECLIPSE server backup management"
    )

    @backup_group.command(
        name="list",
        description="List available server backups"
    )
    @app_commands.guild_only()
    async def list_backups(self, interaction: discord.Interaction):

        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "Administrator permissions required.",
                ephemeral=True
            )
            return

        rows = await self.manager.list_backups(
            interaction.guild.id
        )

        if not rows:
            await interaction.response.send_message(
                "No backups found for this server.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="ECLIPSE BACKUP LIBRARY",
            color=discord.Color.blurple()
        )

        for row in rows[:15]:
            embed.add_field(
                name=row["backup_id"],
                value=(
                    f"Status: `{row['status']}`\n"
                    f"Channels: `{row['total_channels']}`\n"
                    f"Messages: `{row['total_messages']}`\n"
                    f"Attachments: `{row['total_attachments']}`"
                ),
                inline=False
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @backup_group.command(
        name="info",
        description="View backup information"
    )
    @app_commands.guild_only()
    async def backup_info(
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

        result = await self.manager.get_backup_statistics(
            backup_id
        )

        if not result:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        backup = result["backup"]

        if str(backup["guild_id"]) != str(interaction.guild.id):
            await interaction.response.send_message(
                "This backup does not belong to your server.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="BACKUP INFORMATION",
            color=discord.Color.blurple()
        )

        embed.add_field(
            name="Backup ID",
            value=backup["backup_id"],
            inline=False
        )
        embed.add_field(
            name="Original server",
            value=backup["guild_name"]
        )
        embed.add_field(
            name="Status",
            value=backup["status"]
        )
        embed.add_field(
            name="Channels",
            value=str(result["channels"])
        )
        embed.add_field(
            name="Messages",
            value=str(result["messages"])
        )
        embed.add_field(
            name="Attachments",
            value=str(result["attachments"])
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @backup_group.command(
        name="delete",
        description="Delete a saved backup"
    )
    @app_commands.guild_only()
    async def delete_backup(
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

        backup = await self.manager.get_backup(backup_id)

        if not backup:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        if str(backup["guild_id"]) != str(interaction.guild.id):
            await interaction.response.send_message(
                "This backup does not belong to your server.",
                ephemeral=True
            )
            return

        try:
            deleted = await self.manager.delete_backup(backup_id)

            await interaction.response.send_message(
                "Backup deleted successfully."
                if deleted
                else "Backup could not be deleted.",
                ephemeral=True
            )

        except ValueError as error:
            await interaction.response.send_message(
                str(error),
                ephemeral=True
            )

    @backup_group.command(
        name="load",
        description="Load a backup into this server"
    )
    @app_commands.guild_only()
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

        backup = await self.manager.get_backup(backup_id)

        if not backup or backup["status"] != "completed":
            await interaction.response.send_message(
                "Backup not found or is incomplete.",
                ephemeral=True
            )
            return

        backup_path = BACKUP_DIR / backup_id

        if not backup_path.is_dir():
            await interaction.response.send_message(
                "Backup media directory is missing.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            "Backup validated. Restore engine integration is the next step. "
            "No channels or messages have been changed.",
            ephemeral=True
        )


async def setup(bot):
    await bot.add_cog(BackupCommands(bot))
