import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import Button, View
import aiosqlite
import datetime
from datetime import timedelta

class ApproveView(View):
    def __init__(self, user_id: int, amount: float):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.amount = amount

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.green)
    async def approve(self, interaction: discord.Interaction, button: Button):
        now = datetime.datetime.utcnow()
        timer_end = (now + timedelta(hours=24)).isoformat()

        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                INSERT INTO users (user_id, total, timer_end, restricted)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    total = total + ?,
                    timer_end = ?,
                    restricted = 0
            """, (self.user_id, self.amount, timer_end, self.amount, timer_end))
            await db.commit()

            async with db.execute("SELECT total FROM users WHERE user_id = ?", (self.user_id,)) as cursor:
                row = await cursor.fetchone()
                total = row[0] if row else self.amount

        await interaction.response.send_message(
            f"Approved ${self.amount:.2f} for <@{self.user_id}>. New total: ${total:.2f}",
            ephemeral=True
        )
        button.disabled = True
        await interaction.message.edit(view=self)

        try:
            user = await interaction.client.fetch_user(self.user_id)
            await user.send(f"Your ${self.amount:.2f} tribute was approved. Timer reset.")
        except:
            pass

class Drain(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    total REAL DEFAULT 0,
                    timer_end TEXT,
                    restricted INTEGER DEFAULT 0
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            await db.commit()

    async def get_staff_channel(self, guild_id: int):
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute(
                "SELECT value FROM config WHERE key = ?", (f"staff_channel_{guild_id}",)
            ) as cursor:
                row = await cursor.fetchone()
                return int(row[0]) if row else None

    @app_commands.command(name="setstaffchannel", description="Set the channel where tribute approvals are sent")
    @app_commands.describe(channel="Channel for approval requests")
    @app_commands.default_permissions(administrator=True)
    async def setstaffchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                INSERT INTO config (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = ?
            """, (f"staff_channel_{interaction.guild.id}", str(channel.id), str(channel.id)))
            await db.commit()
        await interaction.response.send_message(
            f"Staff channel set to {channel.mention}", ephemeral=True
        )

    @app_commands.command(name="tribute", description="Request a tribute log (needs staff approval)")
    @app_commands.describe(amount="Amount you sent")
    async def tribute(self, interaction: discord.Interaction, amount: float):
        if amount <= 0:
            await interaction.response.send_message("Amount must be positive.", ephemeral=True)
            return

        channel_id = await self.get_staff_channel(interaction.guild.id)
        if not channel_id:
            await interaction.response.send_message(
                "No staff channel set. An admin needs to use `/setstaffchannel` first.",
                ephemeral=True
            )
            return

        staff_channel = self.bot.get_channel(channel_id)
        if not staff_channel:
            await interaction.response.send_message("Staff channel not found.", ephemeral=True)
            return

        view = ApproveView(interaction.user.id, amount)
        await staff_channel.send(
            f"<@{interaction.user.id}> claims a **${amount:.2f}** tribute.",
            view=view
        )
        await interaction.response.send_message("Tribute request sent for approval.", ephemeral=True)

    @app_commands.command(name="balance", description="Check your tribute total and timer")
    async def balance(self, interaction: discord.Interaction):
        user_id = interaction.user.id
        async with aiosqlite.connect("drain.db") as db:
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

async def setup(bot):
    await bot.add_cog(Drain(bot))