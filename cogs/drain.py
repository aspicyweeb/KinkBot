import discord
from discord import app_commands
from discord.ext import commands, tasks
import aiosqlite
import datetime
from datetime import timedelta

class Drain(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = "drain.db"
        self.check_timers.start()

    async def cog_load(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    total REAL DEFAULT 0,
                    timer_end TEXT,
                    min_amount REAL DEFAULT 10,
                    restricted INTEGER DEFAULT 0
                )
            """)
            await db.commit()

    def cog_unload(self):
        self.check_timers.cancel()

    @app_commands.command(name="tribute", description="Log a tribute and reset your timer")
    @app_commands.describe(amount="Amount you sent")
    async def tribute(self, interaction: discord.Interaction, amount: float):
        if amount <= 0:
            await interaction.response.send_message("Amount must be positive.", ephemeral=True)
            return

        user_id = interaction.user.id
        now = datetime.datetime.utcnow()
        timer_end = (now + timedelta(hours=24)).isoformat()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO users (user_id, total, timer_end, restricted)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    total = total + ?,
                    timer_end = ?,
                    restricted = 0
            """, (user_id, amount, timer_end, amount, timer_end))
            await db.commit()

            async with db.execute("SELECT total FROM users WHERE user_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                total = row[0] if row else amount

        await interaction.response.send_message(
            f"Tribute of ${amount:.2f} logged. Total: ${total:.2f}. Timer reset for 24h.",
            ephemeral=True
        )

    @app_commands.command(name="balance", description="Check your tribute total and timer")
    async def balance(self, interaction: discord.Interaction):
        user_id = interaction.user.id
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT total, timer_end, restricted FROM users WHERE user_id = ?", (user_id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            await interaction.response.send_message("No tributes logged yet.", ephemeral=True)
            return

        total, timer_end_str, restricted = row
        timer_end = datetime.datetime.fromisoformat(timer_end_str) if timer_end_str else None
        now = datetime.datetime.utcnow()

        if timer_end and timer_end > now:
            remaining = timer_end - now
            hours = int(remaining.total_seconds() // 3600)
            mins = int((remaining.total_seconds() % 3600) // 60)
            time_left = f"{hours}h {mins}m"
        else:
            time_left = "Expired"

        status = "Restricted" if restricted else "Active"
        await interaction.response.send_message(
            f"Total: ${total:.2f}\nTimer: {time_left}\nStatus: {status}",
            ephemeral=True
        )

    @tasks.loop(minutes=5)
    async def check_timers(self):
        now = datetime.datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT user_id FROM users WHERE timer_end < ? AND restricted = 0", (now,)
            ) as cursor:
                expired = await cursor.fetchall()

            for (user_id,) in expired:
                await db.execute(
                    "UPDATE users SET restricted = 1 WHERE user_id = ?", (user_id,)
                )
            await db.commit()

    @check_timers.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Drain(bot))