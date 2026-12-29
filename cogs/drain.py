import discord
from discord import app_commands
from discord.ext import commands, tasks
from discord.ui import Button, View
import aiosqlite
import datetime
from datetime import timedelta

class ApproveView(View):
    def __init__(self, user_id: int, amount: float, guild_id: int, approve_emote: str, deny_emote: str, collateral_emote: str):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.amount = amount
        self.guild_id = guild_id

        approve_btn = Button(label="Approve", style=discord.ButtonStyle.secondary, emoji=approve_emote)
        deny_btn = Button(label="Deny", style=discord.ButtonStyle.secondary, emoji=deny_emote)
        collateral_btn = Button(label="Post Collateral", style=discord.ButtonStyle.secondary, emoji=collateral_emote)

        approve_btn.callback = self.approve
        deny_btn.callback = self.deny
        collateral_btn.callback = self.post_collateral

        self.add_item(approve_btn)
        self.add_item(deny_btn)
        self.add_item(collateral_btn)

    async def approve(self, interaction: discord.Interaction):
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
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        try:
            user = await interaction.client.fetch_user(self.user_id)
            await user.send(f"Your ${self.amount:.2f} tribute was approved. Timer reset.")
        except:
            pass

    async def deny(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"Denied tribute request from <@{self.user_id}>.",
            ephemeral=True
        )
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        try:
            user = await interaction.client.fetch_user(self.user_id)
            await user.send(f"Your ${self.amount:.2f} tribute request was denied.")
        except:
            pass

    async def post_collateral(self, interaction: discord.Interaction):
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute(
                "SELECT collateral FROM users WHERE user_id = ?", (self.user_id,)
            ) as cursor:
                row = await cursor.fetchone()
                collateral = row[0] if row and row[0] else f"<@{self.user_id}> collateral posted manually."

            await db.execute(
                "UPDATE users SET restricted = 1 WHERE user_id = ?", (self.user_id,)
            )
            await db.commit()

        public_channel = None
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute(
                "SELECT value FROM config WHERE key = ?", (f"public_channel_{self.guild_id}",)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    public_channel = interaction.client.get_channel(int(row[0]))

        if public_channel:
            await public_channel.send(f"**Collateral posted**\n{collateral}\n(<@{self.user_id}>)")
            await interaction.response.send_message("Collateral posted.", ephemeral=True)
        else:
            await interaction.response.send_message("No public channel set.", ephemeral=True)

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

class Drain(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_timers.start()

    def cog_unload(self):
        self.check_timers.cancel()

    async def cog_load(self):
        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    total REAL DEFAULT 0,
                    timer_end TEXT,
                    restricted INTEGER DEFAULT 0,
                    collateral TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            await db.commit()

    async def get_config(self, key: str):
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute("SELECT value FROM config WHERE key = ?", (key,)) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def set_config(self, key: str, value: str):
        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                INSERT INTO config (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = ?
            """, (key, value, value))
            await db.commit()

    @app_commands.command(name="setstaffchannel", description="Set channel for tribute approval requests")
    @app_commands.describe(channel="Private staff channel")
    @app_commands.default_permissions(administrator=True)
    async def setstaffchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.set_config(f"staff_channel_{interaction.guild.id}", str(channel.id))
        await interaction.response.send_message(f"Staff channel set to {channel.mention}", ephemeral=True)

    @app_commands.command(name="setpublicchannel", description="Set channel where collateral gets posted")
    @app_commands.describe(channel="Public channel for collateral")
    @app_commands.default_permissions(administrator=True)
    async def setpublicchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.set_config(f"public_channel_{interaction.guild.id}", str(channel.id))
        await interaction.response.send_message(f"Public channel set to {channel.mention}", ephemeral=True)

    @app_commands.command(name="setapproveemote", description="Set the Approve button emote")
    @app_commands.describe(emote="Emote for Approve button")
    @app_commands.default_permissions(administrator=True)
    async def setapproveemote(self, interaction: discord.Interaction, emote: str):
        await self.set_config("approve_emote", emote)
        await interaction.response.send_message(f"Approve emote set to {emote}", ephemeral=True)

    @app_commands.command(name="setdenyemote", description="Set the Deny button emote")
    @app_commands.describe(emote="Emote for Deny button")
    @app_commands.default_permissions(administrator=True)
    async def setdenyemote(self, interaction: discord.Interaction, emote: str):
        await self.set_config("deny_emote", emote)
        await interaction.response.send_message(f"Deny emote set to {emote}", ephemeral=True)

    @app_commands.command(name="setcollateralemote", description="Set the Post Collateral button emote")
    @app_commands.describe(emote="Emote for Post Collateral button")
    @app_commands.default_permissions(administrator=True)
    async def setcollateralemote(self, interaction: discord.Interaction, emote: str):
        await self.set_config("collateral_emote", emote)
        await interaction.response.send_message(f"Collateral emote set to {emote}", ephemeral=True)

    @app_commands.command(name="setcollateral", description="Set your public collateral message")
    @app_commands.describe(text="What gets posted if your timer expires")
    async def setcollateral(self, interaction: discord.Interaction, text: str):
        async with aiosqlite.connect("drain.db") as db:
            await db.execute("""
                INSERT INTO users (user_id, collateral) VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET collateral = ?
            """, (interaction.user.id, text, text))
            await db.commit()
        await interaction.response.send_message("Collateral saved.", ephemeral=True)

    @app_commands.command(name="tribute", description="Request a tribute log (needs staff approval)")
    @app_commands.describe(amount="Amount you sent")
    async def tribute(self, interaction: discord.Interaction, amount: float):
        if amount <= 0:
            await interaction.response.send_message("Amount must be positive.", ephemeral=True)
            return

        channel_id = await self.get_config(f"staff_channel_{interaction.guild.id}")
        if not channel_id:
            await interaction.response.send_message("No staff channel set. Use `/setstaffchannel` first.", ephemeral=True)
            return

        staff_channel = self.bot.get_channel(int(channel_id))
        if not staff_channel:
            await interaction.response.send_message("Staff channel not found.", ephemeral=True)
            return

        approve_emote = await self.get_config("approve_emote") or "✅"
        deny_emote = await self.get_config("deny_emote") or "❌"
        collateral_emote = await self.get_config("collateral_emote") or "💀"

        embed = discord.Embed(
            title="Tribute Request",
            description=f"<@{interaction.user.id}> claims a **${amount:.2f}** tribute.\n\nUse the buttons below.",
            color=0x2b2d31
        )
        embed.set_footer(text="KinkBot")

        view = ApproveView(
            interaction.user.id,
            amount,
            interaction.guild.id,
            approve_emote,
            deny_emote,
            collateral_emote
        )
        await staff_channel.send(embed=embed, view=view)
        await interaction.response.send_message("Tribute request sent for approval.", ephemeral=True)

    @app_commands.command(name="balance", description="Check your tribute total and timer")
    async def balance(self, interaction: discord.Interaction):
        user_id = interaction.user.id
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute(
                "SELECT total, timer_end, restricted, collateral FROM users WHERE user_id = ?", (user_id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            await interaction.response.send_message("No record yet.", ephemeral=True)
            return

        total, timer_end_str, restricted, collateral = row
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
        coll = collateral or "None set"
        await interaction.response.send_message(
            f"Total: ${total:.2f}\nTimer: {time_left}\nStatus: {status}\nCollateral: {coll}",
            ephemeral=True
        )

    @tasks.loop(minutes=2)
    async def check_timers(self):
        now = datetime.datetime.utcnow().isoformat()
        async with aiosqlite.connect("drain.db") as db:
            async with db.execute(
                "SELECT user_id, collateral FROM users WHERE timer_end < ? AND restricted = 0 AND timer_end IS NOT NULL",
                (now,)
            ) as cursor:
                expired = await cursor.fetchall()

            for user_id, collateral in expired:
                await db.execute("UPDATE users SET restricted = 1 WHERE user_id = ?", (user_id,))

                for guild in self.bot.guilds:
                    public_id = await self.get_config(f"public_channel_{guild.id}")
                    if not public_id:
                        continue
                    channel = guild.get_channel(int(public_id))
                    member = guild.get_member(user_id)
                    if channel and member:
                        msg = collateral or f"<@{user_id}> failed to tribute in time."
                        await channel.send(f"**Collateral posted**\n{msg}\n(<@{user_id}>)")
                        break
            await db.commit()

    @check_timers.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Drain(bot))