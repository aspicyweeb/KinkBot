import discord
from discord import app_commands
from discord.ext import commands, tasks
import aiosqlite
import datetime

class Escalation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_loop.start()

    def cog_unload(self):
        self.check_loop.cancel()

    async def cog_load(self):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS escalation (
                    guild_id INTEGER,
                    user_id INTEGER,
                    deadline TEXT,
                    stage INTEGER DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS escalation_config (
                    guild_id INTEGER PRIMARY KEY,
                    warning_channel INTEGER,
                    restricted_role INTEGER
                )
            """)
            await db.commit()

    @app_commands.command(name="setwarningchannel", description="Channel for escalation pings")
    @app_commands.default_permissions(administrator=True)
    async def setwarningchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                INSERT INTO escalation_config (guild_id, warning_channel) VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET warning_channel = ?
            """, (interaction.guild.id, channel.id, channel.id))
            await db.commit()
        await interaction.response.send_message(f"Warning channel set to {channel.mention}", ephemeral=True)

    @app_commands.command(name="startdeadline", description="Start a deadline for a member")
    @app_commands.describe(member="Member", hours="Hours until first warning")
    @app_commands.default_permissions(administrator=True)
    async def startdeadline(self, interaction: discord.Interaction, member: discord.Member, hours: int = 24):
        deadline = (datetime.datetime.utcnow() + datetime.timedelta(hours=hours)).isoformat()
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                INSERT INTO escalation (guild_id, user_id, deadline, stage)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET deadline = ?, stage = 0
            """, (interaction.guild.id, member.id, deadline, deadline))
            await db.commit()
        await interaction.response.send_message(f"Deadline started for {member.mention}.", ephemeral=True)
        try:
            await member.send(f"A {hours}h deadline was set. You'll get a private reminder first.")
        except:
            pass

    @app_commands.command(name="cleardeadline", description="Clear your own deadline")
    async def cleardeadline(self, interaction: discord.Interaction):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "DELETE FROM escalation WHERE guild_id = ? AND user_id = ?",
                (interaction.guild.id, interaction.user.id)
            )
            await db.commit()
        await interaction.response.send_message("Your deadline was cleared.", ephemeral=True)

    @tasks.loop(minutes=5)
    async def check_loop(self):
        now = datetime.datetime.utcnow().isoformat()
        async with aiosqlite.connect("bot.db") as db:
            async with db.execute(
                "SELECT guild_id, user_id, deadline, stage FROM escalation WHERE deadline < ?",
                (now,)
            ) as cursor:
                rows = await cursor.fetchall()

            for guild_id, user_id, deadline, stage in rows:
                guild = self.bot.get_guild(guild_id)
                if not guild:
                    continue
                member = guild.get_member(user_id)
                if not member:
                    continue

                async with db.execute(
                    "SELECT warning_channel, restricted_role FROM escalation_config WHERE guild_id = ?",
                    (guild_id,)
                ) as cursor:
                    config = await cursor.fetchone()

                warning_channel = guild.get_channel(config[0]) if config and config[0] else None
                restricted_role = guild.get_role(config[1]) if config and config[1] else None

                if stage == 0:
                    try:
                        await member.send("Reminder: your deadline passed. Next step is a server ping.")
                    except:
                        pass
                    await db.execute(
                        "UPDATE escalation SET stage = 1, deadline = ? WHERE guild_id = ? AND user_id = ?",
                        ((datetime.datetime.utcnow() + datetime.timedelta(hours=1)).isoformat(), guild_id, user_id)
                    )
                elif stage == 1 and warning_channel:
                    await warning_channel.send(f"{member.mention} deadline missed.")
                    await db.execute(
                        "UPDATE escalation SET stage = 2, deadline = ? WHERE guild_id = ? AND user_id = ?",
                        ((datetime.datetime.utcnow() + datetime.timedelta(hours=1)).isoformat(), guild_id, user_id)
                    )
                elif stage == 2 and restricted_role:
                    if restricted_role not in member.roles:
                        await member.add_roles(restricted_role)
                    await db.execute(
                        "DELETE FROM escalation WHERE guild_id = ? AND user_id = ?",
                        (guild_id, user_id)
                    )

            await db.commit()

    @check_loop.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Escalation(bot))
