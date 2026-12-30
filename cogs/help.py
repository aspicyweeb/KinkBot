import discord
from discord import app_commands
from discord.ext import commands

class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="commands", description="List all available commands")
    async def commands_list(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Commands",
            color=0x2b2d31
        )

        embed.add_field(
            name="Roles",
            value=(
                "`/optin` — Opt in to role management\n"
                "`/optout` — Opt out and remove managed roles\n"
                "`/setactiverole` — Set the active role (admin)\n"
                "`/setrestrictedrole` — Set the restricted role (admin)\n"
                "`/setstatus` — Set a member’s status (admin)"
            ),
            inline=False
        )

        embed.add_field(
            name="Tasks",
            value=(
                "`/assigntask` — Assign a task (admin)\n"
                "`/submittask` — Submit proof for a task\n"
                "`/mytasks` — View your open tasks\n"
                "`/leavetasks` — Clear all your tasks"
            ),
            inline=False
        )

        embed.add_field(
            name="Escalation",
            value=(
                "`/startdeadline` — Start a deadline (admin)\n"
                "`/cleardeadline` — Clear your deadline\n"
                "`/setwarningchannel` — Set warning channel (admin)"
            ),
            inline=False
        )

        embed.add_field(
            name="Other",
            value="`/commands` — Show this list",
            inline=False
        )

        embed.set_footer(text="KinkBot")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Help(bot))