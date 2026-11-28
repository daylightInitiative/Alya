from typing import Optional
import discord

# for storing the state of the localized bot object for external modules to use
class DiscordBotState:
    bot = None

BotState = DiscordBotState()