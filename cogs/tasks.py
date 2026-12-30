import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import Button, View
import aiosqlite
import datetime

class TaskReviewView(View):
    def __init__(self, task_id: int):
        super().__init__(timeout=None)
        self.task_id = task_id

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.secondary)
    async def approve(self, interaction: discord.Interaction, button: Button):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "UPDATE tasks SET status = 'approved' WHERE id = ?",
                (self.task_id,)
            )
            await db.commit()
        await interaction.response.send_message("Task approved.", ephemeral=True)
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.secondary)
    async def deny(self, interaction: discord.Interaction, button: Button):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "UPDATE tasks SET status = 'denied' WHERE id = ?",
                (self.task_id,)
            )
            await db.commit()
        await interaction.response.send_message("Task denied.", ephemeral=True)
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

class Tasks(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    description TEXT,
                    deadline TEXT,
                    status TEXT DEFAULT 'open',
                    proof TEXT
                )
            """)
            await db.commit()

    @app_commands.command(name="assigntask", description="Assign a task")
    @app_commands.describe(member="Member", task="Task description", hours="Hours until deadline")
    @app_commands.default_permissions(administrator=True)
    async def assigntask(self, interaction: discord.Interaction, member: discord.Member, task: str, hours: int = 24):
        deadline = (datetime.datetime.utcnow() + datetime.timedelta(hours=hours)).isoformat()
        async with aiosqlite.connect("bot.db") as db:
            cursor = await db.execute(
                "INSERT INTO tasks (guild_id, user_id, description, deadline) VALUES (?, ?, ?, ?)",
                (interaction.guild.id, member.id, task, deadline)
            )
            await db.commit()
            task_id = cursor.lastrowid

        await interaction.response.send_message(
            f"Task #{task_id} assigned to {member.mention}: {task}\nDeadline: {hours}h",
            ephemeral=True
        )
        try:
            await member.send(f"New task #{task_id}: {task}\nDeadline in {hours} hours. Use `/submittask` when done.")
        except:
            pass

    @app_commands.command(name="submittask", description="Submit proof for a task")
    @app_commands.describe(task_id="Task number", proof="Proof text or link")
    async def submittask(self, interaction: discord.Interaction, task_id: int, proof: str):
        async with aiosqlite.connect("bot.db") as db:
            async with db.execute(
                "SELECT user_id, status FROM tasks WHERE id = ? AND guild_id = ?",
                (task_id, interaction.guild.id)
            ) as cursor:
                row = await cursor.fetchone()

            if not row or row[0] != interaction.user.id:
                await interaction.response.send_message("Task not found or not yours.", ephemeral=True)
                return
            if row[1] != "open":
                await interaction.response.send_message("Task already submitted.", ephemeral=True)
                return

            await db.execute(
                "UPDATE tasks SET status = 'pending', proof = ? WHERE id = ?",
                (proof, task_id)
            )
            await db.commit()

        # Send to a staff channel if you set one, otherwise just confirm
        await interaction.response.send_message("Submitted for review.", ephemeral=True)

        # Optional: post to a review channel. For now it just marks pending.
        # You can add a staff channel config later if you want the review buttons here.

    @app_commands.command(name="mytasks", description="See your open tasks")
    async def mytasks(self, interaction: discord.Interaction):
        async with aiosqlite.connect("bot.db") as db:
            async with db.execute(
                "SELECT id, description, deadline, status FROM tasks WHERE guild_id = ? AND user_id = ? AND status = 'open'",
                (interaction.guild.id, interaction.user.id)
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            await interaction.response.send_message("No open tasks.", ephemeral=True)
            return

        text = "\n".join(f"**#{r[0]}** — {r[1]} (due {r[2][:16]})" for r in rows)
        await interaction.response.send_message(f"**Your tasks:**\n{text}", ephemeral=True)

    @app_commands.command(name="leavetasks", description="Clear all your tasks and opt out")
    async def leavetasks(self, interaction: discord.Interaction):
        async with aiosqlite.connect("bot.db") as db:
            await db.execute(
                "DELETE FROM tasks WHERE guild_id = ? AND user_id = ?",
                (interaction.guild.id, interaction.user.id)
            )
            await db.commit()
        await interaction.response.send_message("All your tasks cleared.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(Tasks(bot))