
import shutil
import discord

from discord import app_commands
from discord.ext import commands

from config import BACKUP_DIR


class BackupManager(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    backup_group = app_commands.Group(
        name="backup",
        description="Manage server backups"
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

        rows = await self.bot.db.fetch_all(
            """
            SELECT backup_id, guild_name, created_at,
                   status, total_channels, total_messages,
                   total_attachments
            FROM backups
            ORDER BY created_at DESC
            """
        )

        if not rows:
            await interaction.response.send_message(
                "No backups found.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="ECLIPSE BACKUP | Backup Library",
            color=discord.Color.blurple()
        )

        for row in rows[:15]:
            embed.add_field(
                name=row["guild_name"],
                value=(
                    f"ID: `{row['backup_id']}`\n"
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
        description="View information about a backup"
    )
    @app_commands.guild_only()
    @app_commands.describe(
        backup_id="The ID of the backup"
    )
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

        row = await self.bot.db.fetch_one(
            """
            SELECT *
            FROM backups
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        if not row:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="Backup Information",
            color=discord.Color.blurple()
        )

        embed.add_field(name="Backup ID", value=row["backup_id"])
        embed.add_field(name="Server", value=row["guild_name"])
        embed.add_field(name="Status", value=row["status"])
        embed.add_field(
            name="Created",
            value=row["created_at"],
            inline=False
        )
        embed.add_field(
            name="Channels",
            value=str(row["total_channels"])
        )
        embed.add_field(
            name="Messages",
            value=str(row["total_messages"])
        )
        embed.add_field(
            name="Attachments",
            value=str(row["total_attachments"])
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @backup_group.command(
        name="delete",
        description="Delete a backup and its media"
    )
    @app_commands.guild_only()
    @app_commands.describe(
        backup_id="The ID of the backup to delete"
    )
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

        row = await self.bot.db.fetch_one(
            """
            SELECT backup_id
            FROM backups
            WHERE backup_id = ?
            """,
            (backup_id,)
        )

        if not row:
            await interaction.response.send_message(
                "Backup not found.",
                ephemeral=True
            )
            return

        backup_path = BACKUP_DIR / backup_id

        await self.bot.db.execute(
            "DELETE FROM backups WHERE backup_id = ?",
            (backup_id,)
        )

        if backup_path.exists():
            shutil.rmtree(backup_path)

        await interaction.response.send_message(
            f"Backup `{backup_id}` and its stored media were deleted.",
            ephemeral=True
        )


async def setup(bot):
    await bot.add_cog(BackupManager(bot))
