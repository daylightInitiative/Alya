import re
import heapq
import datetime
from typing import Optional
from discord.ext import commands
from dbmanager import DBManager, deep_get, deep_get_as_type, rows_to_dict
from logFormat import getMainLogger
import humanize
import discord

from state import BotState
# since we are using discord's AutoShardedBot a variable like this won;t cause problems
timers_heap = []
active_timer_ids = set()

# we're keeping the ticking timers inside the heap object but the records persist in the database, that way they
# are both persistent but also its performant and no tricky within database counting i would if we were using postgres but, more analog this way
# 

log = getMainLogger()

TIMER_PENDING = 'pending'
TIMER_EXPIRED = 'expired'

def set_active_timer(timer):
    pass

def print_deltatime(dt) -> str:
    now = datetime.datetime.now()
    delta = now - dt
    return humanize.naturaldelta(delta)

async def send_user_notification(bot: discord.Client, user_id: int, message: Optional[str] = None, embed: Optional[discord.Embed] = None):
    user = bot.get_user(user_id) or await bot.fetch_user(user_id)
    if user:
        await user.send(content=message, embed=embed)

async def load_timers(db: DBManager):

    # heapify the list
    heapq.heapify(timers_heap)

    # capture all previously active timers, they're self cleaning up and incremental culling is not a priority
    timer_rows, timer_cols = await db.read(query_str="""
        SELECT id, timer_state, created_at, expires_at
            FROM user_timers
            WHERE timer_state != 'expired'
    """, get_columns=True)

    fetched_timers = rows_to_dict(timer_rows, timer_cols)
    log.warning(fetched_timers)

    # add the timers to the active set
    # add timerid, 
    for timer in fetched_timers:
        active_timer_ids.add(timer["id"])
        # now lets add it to the min heap
        # its important to make a unique value, that way it can always be unique
        log.info(print_deltatime(timer["expires_at"]))

        heapq.heappush(timers_heap, (timer["expires_at"], timer["id"], timer))
        # we are only going to add an old timer if it is not expired.
        if timer["expires_at"] >= datetime.datetime.now():
            #heapq.heappush(timers_heap, (timer["expires_at"], timer["id"], timer))
            pass
        else:
            # cancelled. killed.
            pass
            #await cancel_timer(db=db, timer_id=timer["id"])

    log.info(active_timer_ids)
    log.info(timers_heap)
    return

async def cancel_timer(db: DBManager, timer_id):

    # mark as expired in the database
    # remove from the active timer_id set
    await db.write(query_str="""
        UPDATE user_timers
            SET timer_state = ?
        WHERE id = ?;
    """, params=(TIMER_EXPIRED, timer_id))
    active_timer_ids.discard(timer_id)
    return

async def create_timer(db: DBManager, total_seconds, creator_id):

    try:
        log.info("Created timer for %d seconds", total_seconds)
        
        # create our timedate object from seconds
        td = datetime.datetime.now() + datetime.timedelta(seconds=total_seconds)

        timer_id = deep_get_as_type(
            await db.write(query_str="""
                INSERT INTO user_timers (timer_state, expires_at, creator_id) VALUES (?, ?, ?)
                    RETURNING id
            """, fetch=True, params=(TIMER_PENDING, td, creator_id)),
        int, 0)

        heapq.heappush(timers_heap, (td, timer_id, {
            "id": timer_id,
            "timer_state": TIMER_PENDING,
            "created_at": datetime.datetime.now(),
            "expires_at": td,
            "creator_id": creator_id
        }))
    
        active_timer_ids.add(timer_id)
    except Exception as e:
        print(f"Error occured while creating a timer: {e}")

async def poll_timers() -> None:
    #print("heartbeat")
    now = datetime.datetime.now()

    # (datetime.datetime(2026, 11, 28, 10, 14, 6, 115978), {'id': 1, 'timer_state': 'pending', 'created_at': datetime.datetime(2026, 11, 28, 15, 9, 6), 'expires_at': datetime.datetime(2026, 11, 28, 10, 14, 6, 115978)})
    log.info(timers_heap)

    if not timers_heap:
        return

    # if the timer at the beginning is equal to now
    if timers_heap[0][0] <= now:
        scheduled_time, timer_id, timer = heapq.heappop(timers_heap)
        print(f"Executing timer {timer_id}")

        humanized_timestamp = humanize.naturaltime(scheduled_time, future=False)
        embed = discord.Embed(
            title="Timer Concluded",
            description=f"Your timer set for {humanized_timestamp} has finished!",
            color=0xBEBEFE,
        )

        print(timer)
        await send_user_notification(bot=BotState.bot, user_id=timer["creator_id"], message="You have recieved a notification!", embed=embed)
    else:
        pass

def duration_to_string(total_seconds) -> str:
    td = datetime.timedelta(seconds=total_seconds)
    data = {}

    data["weeks"] = td.days // 7
    data["days"] = td.days % 7

    data["hours"], remainder = divmod(td.seconds, 3600)
    data["minutes"], data["seconds"] = divmod(remainder, 60)

    result_str = ""
    for index, (interval, value) in enumerate(data.items()):
        #print(f"index: {index}\tlength:{len(data)}")
        if value != 0:
            result_str += f"{value} {interval}"
        else:
            continue
        if index != 0  and index < len(data) - 1:
            result_str += ", "

    return result_str

# manages the minheap timer scheduling for each user
class TimeConverter(commands.Converter):
    async def convert(self, ctx, argument: str) -> float:
        pattern = re.compile(r'(\d+)\s*(ms|s|m|h|d|w|sec|min|hour|day|week)s?', re.IGNORECASE)
        matches = pattern.findall(argument)
        
        if not matches:
            raise commands.BadArgument("Invalid time format, use '1d5ms' or '5 days' all the way up to weeks.")
            
        # units mapped to their abbreviations
        time_units = {
            'ms': 0.001,
            's': 1, 'sec': 1,
            'm': 60, 'min': 60,
            'h': 3600, 'hour': 3600,
            'd': 86400, 'day': 86400,
            'w': 604800, 'week': 604800
        }
        
        total_seconds = 0
        for value, unit in matches:
            unit_lower = unit.lower()
            if unit_lower in time_units:
                total_seconds += int(value) * time_units[unit_lower]
                
        return total_seconds