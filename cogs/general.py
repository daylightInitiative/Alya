import platform
import random
import discord
from constants import *
from dbmanager import DBManager
from discord import app_commands
from discord.ext import commands, tasks
from logFormat import getMainLogger
from timer import TimeConverter, cancel_timer, create_timer, seconds_to_timestamp, poll_timers

log = getMainLogger()

class FeedbackForm(discord.ui.Modal, title="Feedback"):
    feedback = discord.ui.TextInput(
        label="What do you think about this bot?",
        style=discord.TextStyle.long,
        placeholder="Type your answer here...",
        required=True,
        max_length=256,
    )

    async def on_submit(self, interaction: discord.Interaction):
        self.interaction = interaction
        self.answer = str(self.feedback)
        self.stop()

class TimerButtons(discord.ui.View):
    def __init__(self, db: DBManager, creator_id: int, timer_id: int):
        # timeout=None makes the buttons work indefinitely while the bot is online
        super().__init__(timeout=None)
        self.db = db
        self.creator_id = creator_id
        self.timer_id = timer_id

    @discord.ui.button(label="Delete Timer", style=discord.ButtonStyle.primary, emoji="🗑️", custom_id="delete_timer")
    async def click_me_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # ephemeral=True makes the reply v isible only to the user who clicked

        if interaction.user.id != self.creator_id:
            await interaction.response.send_message("Only the timer creator can delete this.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            await cancel_timer(db=self.db, timer_id=self.timer_id, creator_id=self.creator_id)
            await interaction.followup.send("Successfully deleted timer.", ephemeral=True)
            button.disabled = True
            await interaction.message.edit(view=self)
        except Exception as e:
            await interaction.followup.send("Failed to delete timer.", ephemeral=True)
            log.info(f"Error occurred while deleting a timer: {e}")


class General(commands.Cog, name="general"):
    def __init__(self, bot) -> None:
        self.bot = bot
        self.db = bot.db
        
        self.remove_spoilers_menu = app_commands.ContextMenu(
            name="Remove spoilers",
            callback=self.remove_spoilers
        )
        self.grab_id_menu = app_commands.ContextMenu(
            name="Grab ID",
            callback=self.grab_id
        )
        
        self.bot.tree.add_command(self.remove_spoilers_menu)
        self.bot.tree.add_command(self.grab_id_menu)
        self.log = bot.log if hasattr(bot, "log") else log
        self.update_user_timers.start() # important for cog tasks

    @tasks.loop(seconds=1) # Every five seconds is a sufficient interval for our precision
    async def update_user_timers(self) -> None:
        await poll_timers()

    async def remove_spoilers(self, interaction: discord.Interaction, message: discord.Message) -> None:
        spoiler_attachment = None
        for attachment in message.attachments:
            if attachment.is_spoiler():
                spoiler_attachment = attachment
                break
        embed = discord.Embed(
            title="Message without spoilers",
            description=message.content.replace("||", ""),
            color=SUCCESS_EMBED_COLOR,
        )
        if spoiler_attachment is not None:
            embed.set_image(url=attachment.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def grab_id(self, interaction: discord.Interaction, user: discord.User) -> None:
        embed = discord.Embed(
            description=f"The ID of {user.mention} is `{user.id}`.",
            color=SUCCESS_EMBED_COLOR,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.remove_spoilers_menu.name, type=self.remove_spoilers_menu.type)
        self.bot.tree.remove_command(self.grab_id_menu.name, type=self.grab_id_menu.type)

    # @commands.hybrid_command(
    #     name="Shutdown", description="Internal command for shutting down the bot."
    # )
    # @commands.is_owner()
    # async def shutdown(self, context) -> None:
    #     await context.send("Shutting down...")
    #     await bot.close() need to implement this correctly, maybe even a restart functionality with cog status streams

    @commands.hybrid_command(
        name="help", description="List all commands the bot has loaded."
    )
    async def help(self, context) -> None:
        embed = discord.Embed(
            title="Help", description="List of available commands:", color=SUCCESS_EMBED_COLOR
        )
        for i in self.bot.cogs:
            if i == "owner" and not (await self.bot.is_owner(context.author)):
                continue
            cog = self.bot.get_cog(i.lower())
            commands_list = cog.get_commands()
            data = []
            for command in commands_list:
                description = command.description.partition("\n")
                data.append(f"{command.name} - {description}")
            help_text = "\n".join(data)
            embed.add_field(
                name=i.capitalize(), value=f"```{help_text}```", inline=False
            )
        await context.send(embed=embed)

    @commands.hybrid_command(
        name="botinfo",
        description="Get some useful (or not) information about the bot.",
    )
    async def botinfo(self, context) -> None:
        embed = discord.Embed(
            description="Alya Bot",
            color=SUCCESS_EMBED_COLOR,
        )
        embed.set_author(name="Bot Information")
        embed.add_field(name="Owner:", value="https://github.com/daylightInitiative", inline=True)
        embed.add_field(
            name="Python Version:", value=f"{platform.python_version()}", inline=True
        )
        embed.add_field(
            name="Prefix:",
            value=f"/ (Slash Commands) or {self.bot.bot_prefix} for normal commands",
            inline=False,
        )
        embed.set_footer(text=f"Requested by {context.author}")
        await context.send(embed=embed)

    @commands.hybrid_command(
        name="serverinfo",
        description="Get some useful information about the server.",
    )
    async def serverinfo(self, context) -> None:
        if context.guild is None:
            await context.send("This command can only be used inside a server!", ephemeral=True)
            return

        roles = [role.name for role in context.guild.roles]
        num_roles = len(roles)
        if num_roles > 50:
            roles = roles[:50]
            roles.append(f">>>> Displaying [50/{num_roles}] Roles")
        roles = ", ".join(roles)

        embed = discord.Embed(
            title="**Server Name:**", description=f"{context.guild}", color=SUCCESS_EMBED_COLOR
        )
        if context.guild.icon is not None:
            embed.set_thumbnail(url=context.guild.icon.url)
        embed.add_field(name="Server ID", value=context.guild.id)
        embed.add_field(name="Member Count", value=context.guild.member_count)
        embed.add_field(
            name="Text/Voice Channels", value=f"{len(context.guild.channels)}"
        )
        embed.add_field(name=f"Roles ({len(context.guild.roles)})", value=roles)
        embed.set_footer(text=f"Created at: {context.guild.created_at}")
        await context.send(embed=embed)

    @commands.hybrid_command(
        name="ping",
        description="Check if the bot is alive.",
    )
    async def ping(self, context) -> None:
        embed = discord.Embed(
            title="Pong!",
            description=f"The bot latency is {round(self.bot.latency * 1000)}ms.",
            color=SUCCESS_EMBED_COLOR,
        )
        await context.send(embed=embed)
    
    @commands.hybrid_command(
        name="timer",
        description="Creates a timer given a duration, you will be mentioned after the timer has expired.",
    )
    async def timer(self, context: commands.Context, duration: TimeConverter) -> None:
        #await context.defer(ephemeral=True)

        # create the timer internally
        timer_creator_id = context.author.id
        timer_id = await create_timer(db=self.db, total_seconds=duration, creator_id=timer_creator_id)

        display_time = seconds_to_timestamp(total_seconds=duration)
        embed = discord.Embed(
            title="Timer set",
            description=f"Set a timer for {display_time}. We will mention you when it has concluded.",
            color=SUCCESS_EMBED_COLOR,
        )

        context_view = TimerButtons(db=self.db, creator_id=timer_creator_id, timer_id=timer_id)
        await context.send(embed=embed, view=context_view)

    @commands.hybrid_command(
        name="server",
        description="Get the invite link of the discord server of the bot for some support.",
    )
    async def server(self, context) -> None:
        embed = discord.Embed(
            description=f"Join the support server for the bot, and request an invite.",
            color=0xD75BF4,
        )
        try:
            await context.author.send(embed=embed)
            await context.send("I sent you a private message!")
        except discord.Forbidden:
            await context.send(embed=embed)

    @commands.hybrid_command(
        name="whisper",
        description="Whisper to someone else.",
    )
    @commands.is_owner()
    async def dm(self, context: commands.Context, user: discord.User, *, message: str) -> None:
        try:
            context.defer(ephemeral=True)
            await user.send(message)
            await context.send(f"Sent '{message}' to {user.name}")
            
        except discord.Forbidden:
            await context.send(
                f"Could not message {user.name}. The requested user might have DMs closed.", 
                ephemeral=True
            )



async def setup(bot) -> None:
    await bot.add_cog(General(bot))
