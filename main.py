import logging
import asyncio
import httpx
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils import token
import config

# --- Logging setup ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

token.validate_token = lambda _: True

print("HERE!!!")

# --- In-memory storage ---
# Global dict to store user financial parameters: {user_id: {"balance": float, "reserve": float, "days": int}}
USER_DATA = {}



# --- FSM States ---
class SetupState(StatesGroup):
    waiting_for_balance = State()
    waiting_for_reserve = State()
    waiting_for_days = State()

class BuyState(StatesGroup):
    waiting_for_amount = State()



# --- Initialize Bot and Dispatcher ---
bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ---------------------------------------------------------------------------
# Handlers: /start and Setup Flow
# ---------------------------------------------------------------------------

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Hello! I'm FinGuard. Let's set up your budget.\nWhat is your current **balance**?")
    await state.set_state(SetupState.waiting_for_balance)

@dp.message(SetupState.waiting_for_balance)
async def process_balance(message: types.Message, state: FSMContext):
    try:
        balance = float(message.text)
        await state.update_data(balance=balance)
        await message.answer("Got it. Now, what is your **minimum reserve**? (The amount you don't want to touch)")
        await state.set_state(SetupState.waiting_for_reserve)
    except ValueError:
        await message.answer("Please enter a valid number for your balance.")

@dp.message(SetupState.waiting_for_reserve)
async def process_reserve(message: types.Message, state: FSMContext):
    try:
        reserve = float(message.text)
        await state.update_data(reserve=reserve)
        await message.answer("Almost done. How many **days** are left until your next income?")
        await state.set_state(SetupState.waiting_for_days)
    except ValueError:
        await message.answer("Please enter a valid number for your reserve.")

@dp.message(SetupState.waiting_for_days)
async def process_days(message: types.Message, state: FSMContext):
    try:
        days = int(message.text)
        data = await state.get_data()
        
        # Save to global storage
        user_id = message.from_user.id
        USER_DATA[user_id] = {
            "balance": data['balance'],
            "reserve": data['reserve'],
            "days": days
        }
        
        await state.clear()
        await message.answer(
            f"✅ Setup complete!\n\n"
            f"💰 Balance: {USER_DATA[user_id]['balance']}\n"
            f"🛡️ Reserve: {USER_DATA[user_id]['reserve']}\n"
            f"📅 Days until income: {USER_DATA[user_id]['days']}\n\n"
            "Use /buy to check a purchase or /status to see your info."
        )
    except ValueError:
        await message.answer("Please enter a valid integer for days.")

# ---------------------------------------------------------------------------
# Handlers: /status
# ---------------------------------------------------------------------------

@dp.message(Command("status"))
async def cmd_status(message: types.Message):
    user_id = message.from_user.id
    if user_id not in USER_DATA:
        await message.answer("You haven't set up your budget yet! Run /start first.")
        return
    
    data = USER_DATA[user_id]
    
    # Optional: We could call the API here to get the daily limit and days left
    # But for simplicity, we'll just show the stored base info
    # Or call /analyze_purchase with 0 spend just to get metrics
    async with httpx.AsyncClient() as client:
        try:
            payload = {
                "balance": data["balance"],
                "reserve": data["reserve"],
                "days": data["days"],
                "purchase": 0
            }
            response = await client.post(config.API_URL, json=payload)
            if response.status_code == 200:
                res = response.json()
                await message.answer(
                    f"📊 **Financial Status**\n\n"
                    f"💰 Current Balance: **{res['remaining_balance']}**\n"
                    f"🛡️ Safety Reserve: **{data['reserve']}**\n"
                    f"📈 Daily Limit: **{res['daily_limit']}**\n"
                    f"⏳ Days Left: **{res['days_left']}**\n"
                    f"🗓️ Calendar Days: **{data['days']}**"
                )
            else:
                await message.answer("Could not fetch latest status from API.")
        except Exception as e:
            logger.error(f"API Error: {e}")
            await message.answer(f"API is not reachable. Ensure the backend is running at {config.API_URL}")

# ---------------------------------------------------------------------------
# Handlers: /buy
# ---------------------------------------------------------------------------

@dp.message(Command("buy"))
async def cmd_buy(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id not in USER_DATA:
        await message.answer("Run /start first to set up your budget.")
        return
    
    await message.answer("How much is this purchase?")
    await state.set_state(BuyState.waiting_for_amount)

@dp.message(BuyState.waiting_for_amount)
async def process_buy_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text)
        user_id = message.from_user.id
        user_info = USER_DATA[user_id]
        
        async with httpx.AsyncClient() as client:
            payload = {
                "balance": user_info["balance"],
                "reserve": user_info["reserve"],
                "days": user_info["days"],
                "purchase": amount,
                "description": "Telegram purchase check"
            }
            
            response = await client.post(config.API_URL, json=payload)
            
            if response.status_code == 200:
                res = response.json()
                decision = res["decision"]
                
                # Format Fun Message
                if decision == "approve":
                    msg = "✅ Approved. You're still financially alive."
                elif decision == "warn":
                    msg = "⚠️ Careful... you're pushing your limits."
                else: 
                    msg = "⛔ Denied. This will leave you broke before your next income."
                
                # Update user data with new balance if they actually "buy" 
                # (For now, just a simulation as per requirements)
                # USER_DATA[user_id]["balance"] = res["remaining_balance"]
                
                result_text = (
                    f"{msg}\n\n"
                    f"📉 Daily limit: {res['daily_limit']}\n"
                    f"⌛ Days left: {res['days_left']}\n"
                    f"💰 Remaining balance: {res['remaining_balance']}"
                )
                
                if res.get("explanation"):
                    result_text += f"\n\n🤖 AI Comment: {res['explanation']}"
                
                await message.answer(result_text)
            else:
                await message.answer(f"Error calling API: {response.text}")
                
        await state.clear()
            
    except ValueError:
        await message.answer("Please enter a valid amount.")
    except Exception as e:
        logger.error(f"Purchase error: {e}")
        await message.answer("Sorry, something went wrong.")

# --- Main Entry Point ---
async def main():
    logger.info("Starting FinGuard Bot...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
