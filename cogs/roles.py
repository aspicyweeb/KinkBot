import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite

class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS roles_config (
                    guild_id INTEGER PRIMARY KEY,
                    active_role INTEGER,
                    restricted_role INTEGER
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS opted_in (
                    guild_id INTEGER,
                    user_id INTEGER,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.commit()

    @app_commands.command(name="setactiverole", description="Set the role for active members")
    @app_commands.default_permissions(administrator=True)
    async def setactiverole(self, interaction: discord.Interaction, role: discord.Role):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                INSERT INTO roles_config (guild_id, active_role) VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET active_role = ?
            """, (interaction.guild.id, role.id, role.id))
            await db.commit()
        await interaction.response.send_message(f"Active role set to {role.mention}", ephemeral=True)

    @app_commands.command(name="setrestrictedrole", description="Set the role for restricted members")
    @app_commands.default_permissions(administrator=True)
    async def setrestrictedrole(self, interaction: discord.Interaction, role: discord.Role):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                INSERT INTO roles_config (guild_id, restricted_role) VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET restricted_role = ?
            """, (interaction.guild.id, role.id, role.id))
            await db.commit()
        await interaction.response.send_message(f"Restricted role set to {role.mention}", ephemeral=True)

    @app_commands.command(name="optin", description="Opt in to role management")
    async def optin(self, interaction: discord.Interaction):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "INSERT OR IGNORE INTO opted_in (guild_id, user_id) VALUES (?, ?)",
                (interaction.guild.id, interaction.user.id)
            )
            await db.commit()
        await interaction.response.send_message("You're opted in.", ephemeral=True)

    @app_commands.command(name="optout", description="Opt out and remove managed roles")
    async def optout(self, interaction: discord.Interaction):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "DELETE FROM opted_in WHERE guild_id = ? AND user_id = ?",
                (interaction.guild.id, interaction.user.id)
            )
            async with db.execute(
                "SELECT active_role, restricted_role FROM roles_config WHERE guild_id = ?",
                (interaction.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()
            await db.commit()

        if row:
            active_id, restricted_id = row
            member = interaction.user
            if active_id:
                role = interaction.guild.get_role(active_id)
                if role and role in member.roles:
                    await member.remove_roles(role)
            if restricted_id:
                role = interaction.guild.get_role(restricted_id)
                if role and role in member.roles:
                    await member.remove_roles(role)

        await interaction.response.send_message("Opted out. Managed roles removed.", ephemeral=True)

    @app_commands.command(name="setstatus", description="Set a member's status role")
    @app_commands.describe(member="Member", status="active or restricted")
    @app_commands.default_permissions(administrator=True)
    async def setstatus(self, interaction: discord.Interaction, member: discord.Member, status: str):
        status = status.lower()
        if status not in ("active", "restricted"):
            await interaction.response.send_message("Status must be `active` or `restricted`.", ephemeral=True)
            return

        async with aiosqlite.connect("bot.db") as db:
            async with db.execute(
                "SELECT 1 FROM opted_in WHERE guild_id = ? AND user_id = ?",
                (interaction.guild.id, member.id)
            ) as cursor:
                if not await cursor.fetchone():
                    await interaction.response.send_message("That member hasn't opted in.", ephemeral=True)
                    return

            async with db.execute(
                "SELECT active_role, restricted_role FROM roles_config WHERE guild_id = ?",
                (interaction.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            await interaction.response.send_message("Roles not configured.", ephemeral=True)
            return

        active_id, restricted_id = row
        active_role = interaction.guild.get_role(active_id) if active_id else None
        restricted_role = interaction.guild.get_role(restricted_id) if restricted_id else None

        if status == "active":
            if restricted_role and restricted_role in member.roles:
                await member.remove_roles(restricted_role)
            if active_role and active_role not in member.roles:
                await member.add_roles(active_role)
        else:
            if active_role and active_role in member.roles:
                await member.remove_roles(active_role)
            if restricted_role and restricted_role not in member.roles:
                await member.add_roles(restricted_role)

        await interaction.response.send_message(f"Set {member.mention} to {status}.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(Roles(bot))
