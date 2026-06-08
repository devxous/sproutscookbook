import asyncio
import io
import json
import csv
import sys
import requests
import urllib.parse
import os
import re
import time
import discord
from discord import app_commands
from discord.ext import commands
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont, ImageOps

# devxous project , est.2026 !

# 🔗 Your live published Google Sheet Entire Document CSV link
GOOGLE_SHEET_CSV_URL = "https://docs.google.com/spreadsheets/d/e/2PACX-1vQ9o2oHHFX5V0sfrg_f3WrwpSEhtHol0aFeXK_RtUUno3eqIJy7zNTmY_lrDmoRp6rFBpPtUJ1MCqp0/pub?output=csv"


# --- STEP 1: SHEET FETCHING & WIKI RESOLUTION ---
def clean_header_string(text):
    if not text:
        return ""
    cleaned = re.sub(r'[^a-zA-Z0-9 ]', '', text)
    return cleaned.lower().strip()

def fetch_stats_from_google_sheets(toon_name):
    try:
        print(f"📊 Fetching live stats for {toon_name} from Google Sheets...")
        cache_buster_url = f"{GOOGLE_SHEET_CSV_URL}&cb={int(time.time())}"
        response = requests.get(cache_buster_url, timeout=10)
        response.raise_for_status()
        
        response.encoding = 'utf-8'
        raw_csv_text = io.StringIO(response.text)
        csv_reader = csv.DictReader(raw_csv_text)
        
        cleaned_rows = []
        for row in csv_reader:
            cleaned_row = {clean_header_string(k): v for k, v in row.items() if k is not None}
            cleaned_rows.append(cleaned_row)
        
        for row in cleaned_rows:
            name_key = next((k for k in row.keys() if 'name' in k or 'toon' in k), None)
            if name_key and row.get(name_key, '').strip().lower() == toon_name.lower().strip():
                def get_val(stat_keyword):
                    k = next((x for x in row.keys() if stat_keyword in x), None)
                    if k:
                        val_str = row.get(k, '').strip()
                        digit = ''.join(filter(str.isdigit, val_str))
                        if digit:
                            return int(digit)
                    return 3
                return {
                    "Heart": get_val("heart"),
                    "Skill": get_val("skill"),
                    "Movement": get_val("movement"),
                    "Stamina": get_val("stamina"),
                    "Stealth": get_val("stealth"),
                    "Extraction": get_val("extract")
                }
    except Exception as e:
        print(f"⚠️ Sheet Sync Failed ({e}). Reverting to baseline metrics.")
    return {"Heart": 3, "Skill": 3, "Movement": 3, "Stamina": 3, "Stealth": 3, "Extraction": 3}

def fetch_wiki_asset_url(item_name):
    formatted_name = item_name.strip().replace(" ", "_").title()
    API_URL = "https://dandys-world-robloxhorror.fandom.com/api.php"
    params = {"action": "parse", "page": formatted_name, "format": "json", "prop": "text", "redirects": "true"}
    headers = {'User-Agent': 'DandysWorldBot/1.0'}
    try:
        response = requests.get(API_URL, params=params, headers=headers, timeout=10)
        api_data = response.json()
        if "error" in api_data: return None
        raw_html = api_data["parse"]["text"]["*"]
        soup = BeautifulSoup(raw_html, 'html.parser')
        image_tag = soup.find('img', class_='pi-image-thumbnail')
        if image_tag: return image_tag['src']
    except:
        pass
    return None

def fetch_toon_data_from_wiki(toon_name, combo_data):
    formatted_name = toon_name.strip().title()
    live_stats = fetch_stats_from_google_sheets(formatted_name)
    
    data = {
        "name": formatted_name,
        "image_url": None,
        "stats": live_stats,
        "suggested_trinkets": combo_data.get("suggested_trinkets", []),
        "optional_trinkets": combo_data.get("optional_trinkets", []),
        "hex_color": combo_data.get("hex_color", "000000"),
        "bio": combo_data.get("bio", f"{formatted_name} is one of the characters present in Dandy's World!")
    }
    
    API_URL = "https://dandys-world-robloxhorror.fandom.com/api.php"
    params = {"action": "parse", "page": formatted_name, "format": "json", "prop": "text", "redirects": "true"}
    try:
        response = requests.get(API_URL, params=params, timeout=10)
        api_data = response.json()
        if "parse" in api_data:
            raw_html = api_data["parse"]["text"]["*"]
            soup = BeautifulSoup(raw_html, 'html.parser')
            image_tag = soup.find('img', class_='pi-image-thumbnail')
            if image_tag: data['image_url'] = image_tag['src']
    except:
        pass
        
    return data

def get_image_from_url(url):
    if not url: return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    try:
        response = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'}, stream=True, timeout=10)
        return Image.open(io.BytesIO(response.content)).convert("RGBA")
    except:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    try: return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))
    except: return (0, 0, 0)

def wrap_text_to_width(text, font, max_width, draw_interface):
    if not text:
        return []
    paragraphs = text.split('\n')
    lines = []

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")  # blank line between paragraphs
            continue

        words = paragraph.split(' ')
        current_line = ""

        for word in words:
            test_line = f"{current_line} {word}".strip()
            try:
                line_width = draw_interface.textlength(test_line, font=font)
            except AttributeError:
                line_width = font.getsize(test_line)[0]

            if line_width <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word

        if current_line:
            lines.append(current_line)

    return lines


# --- STEP 2: IMAGE GENERATION GENERATOR ---
def generate_profile_card_bytes(data):
    CARD_WIDTH = 1040 
    CARD_HEIGHT = 650
    card = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (0, 0, 0, 255)) 
    draw = ImageDraw.Draw(card)
    
    FONT_NAME = "FredokaOne-Regular.ttf"
    try:
        f_title = ImageFont.truetype(FONT_NAME, 46)
        f_sub = ImageFont.truetype(FONT_NAME, 36)
        f_opt_header = ImageFont.truetype(FONT_NAME, 26) 
        f_label = ImageFont.truetype(FONT_NAME, 18) 
        f_bio = ImageFont.truetype(FONT_NAME, 20)
    except:
        f_title = f_sub = f_opt_header = f_label = f_bio = ImageFont.load_default()

    # 1. Portrait Layout
    portrait = get_image_from_url(data['image_url']).resize((200, 200))
    portrait = ImageOps.expand(portrait, border=4, fill="white")
    card.paste(portrait, (55, 55))
    
    # 2. Main Title Text
    draw.text((290, 55), data['name'], fill="white", font=f_title)
    
    # 3. Description Box Panel Layout
    character_base_rgb = hex_to_rgb(data['hex_color'])
    description_box_color = character_base_rgb + (255,)
    box_x1, box_y1, box_x2, box_y2 = 290, 125, 985, 295
    draw.rounded_rectangle([(box_x1, box_y1), (box_x2, box_y2)], radius=12, fill=description_box_color)
    
    wrapped_lines = wrap_text_to_width(data['bio'], f_bio, 655, draw)
    current_text_y = box_y1 + 18
    for line in wrapped_lines:
        draw.text((box_x1 + 20, current_text_y), line, fill="#e1f5f5", font=f_bio)
        current_text_y += 26

    # 4. Dynamic Trinket Layout Pipeline
    draw.text((70, 330), "Suggested Trinkets", fill="white", font=f_sub)
    draw.text((55, 530), "Optional!", fill="white", font=f_opt_header) 
    
    TRINKET_SIZE = 80
    
    # Process Suggested Items
    item_x = 160
    item_y = 375
    for trinket_name in data["suggested_trinkets"]:
        url = fetch_wiki_asset_url(trinket_name)
        img = get_image_from_url(url).resize((TRINKET_SIZE, TRINKET_SIZE))
        card.paste(img, (item_x, item_y), img)
        try:
            text_width = draw.textlength(trinket_name, font=f_label)
        except AttributeError:
            text_width = f_label.getsize(trinket_name)[0]
        centered_x = item_x + (TRINKET_SIZE / 2) - (text_width / 2)
        draw.text((centered_x, item_y + 85), trinket_name, fill="white", font=f_label)
        item_x += 150

    # Process Optional Items
    opt_x = 220
    opt_y = 490 
    for opt_name in data["optional_trinkets"]:
        url = fetch_wiki_asset_url(opt_name)
        img = get_image_from_url(url).resize((TRINKET_SIZE, TRINKET_SIZE)) 
        card.paste(img, (opt_x, opt_y), img)
        try:
            text_width = draw.textlength(opt_name, font=f_label)
        except AttributeError:
            text_width = f_label.getsize(opt_name)[0]
        centered_opt_x = opt_x + (TRINKET_SIZE / 2) - (text_width / 2)
        draw.text((centered_opt_x, opt_y + 85), opt_name, fill="white", font=f_label)
        opt_x += 135

    # Center Section Divider Line
    draw.line([(490, 355), (490, 615)], fill="white", width=4)

    # 5. Graph Column Structure
    draw.text((725, 330), "Stats", fill="white", font=f_sub)
    stat_list = ["Heart", "Skill", "Movement", "Stamina", "Stealth", "Extraction"]
    
    graph_start_x = 680 
    graph_start_y = 395 
    y_spacing = 33
    BAR_MAX_LEN = 190 
    
    draw.line([(graph_start_x, graph_start_y - 10), (graph_start_x, graph_start_y + (y_spacing * 6))], fill="white", width=2)
    draw.line([(graph_start_x, graph_start_y + (y_spacing * 6)), (graph_start_x + BAR_MAX_LEN + 40, graph_start_y + (y_spacing * 6))], fill="white", width=2)
    
    for idx, stat_name in enumerate(stat_list):
        current_y = graph_start_y + (idx * y_spacing)
        draw.text((graph_start_x - 155, current_y), stat_name, fill="white", font=f_label)
        stat_val = max(0, min(5, data['stats'].get(stat_name, 3)))
        fill_width = int((stat_val / 5) * BAR_MAX_LEN)
        if fill_width > 0:
            x1 = graph_start_x + 2
            y1 = current_y + 4
            x2 = graph_start_x + fill_width
            y2 = current_y + 16
            if x2 > x1:
                draw.rectangle([(x1, y1), (x2, y2)], fill=character_base_rgb)
        text_placement_x = graph_start_x + max(fill_width, 15) + 15
        draw.text((text_placement_x, current_y), f"{stat_val}", fill="white", font=f_label)

    # 6. Outer Border Framing System Box
    draw.rectangle([(20, 20), (CARD_WIDTH - 20, CARD_HEIGHT - 20)], outline="white", width=4)

    image_binary = io.BytesIO()
    card.save(image_binary, 'PNG')
    image_binary.seek(0)
    return image_binary


# --- STEP 3: DISCORD BOT COMMAND CONTROLLER ---
class SproutBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        pass

bot = SproutBot() # change accordingly.

@bot.event
async def on_ready():
    print(f"🤖 Bot online! Logged in safely as: {bot.user.name}")
    await bot.change_presence(activity=discord.Game(name="Dandy's World"))

@bot.command(name="sync")
@commands.is_owner()
async def sync_commands(ctx):
    await bot.tree.sync()
    await ctx.send("✅ Slash commands synced globally.")

async def character_name_autocomplete(interaction: discord.Interaction, current: str):
    try:
        if not os.path.exists("builds.json"):
            return []
            
        with open("builds.json", "r", encoding="utf-8") as f:
            all_builds = json.load(f)
            
        choices = sorted(list(all_builds.keys()))
        
        filtered_choices = [
            choice for choice in choices if current.lower() in choice.lower()
        ]
        
        return [
            app_commands.Choice(name=name, value=name) 
            for name in filtered_choices[:25]
        ]
    except discord.errors.NotFound:
        return []  # ✅ Interaction expired — silently ignore, no crash
    except Exception as e:
        print(f"⚠️ Autocomplete error: {e}")
        return []


@bot.tree.command(name="build", description="Generates a customised profile card for Dandy's World toon.")
@app_commands.describe(character_name="The name of the toon profile lookup (e.g. Sprout, Tisha, Brightney)")
@app_commands.autocomplete(character_name=character_name_autocomplete)
async def build_card_command(interaction: discord.Interaction, character_name: str):
    try:
        await interaction.response.defer()
    except discord.errors.NotFound:
        return
    
    try:
        if not os.path.exists("builds.json"):
            await interaction.followup.send("❌ Internal Error: `builds.json` ledger is missing from the bot directory setup.")
            return
            
        with open("builds.json", "r", encoding="utf-8") as f:
            all_builds = json.load(f)
    except Exception as e:
        await interaction.followup.send(f"❌ Critical error parsing local configuration file: `{e}`")
        return

    matched_key = next((k for k in all_builds if k.lower() == character_name.lower()), None)
    if not matched_key:
        await interaction.followup.send(f"❌ Character profile definition for **'{character_name}'** cannot be found inside `builds.json` ledger.")
        return
        
    combo_data = all_builds[matched_key]
    data = await asyncio.to_thread(fetch_toon_data_from_wiki, matched_key, combo_data)

    card_stream = await asyncio.to_thread(generate_profile_card_bytes, data)
    discord_file = discord.File(fp=card_stream, filename="profile_card.png")
    
    embed = discord.Embed(
        title=f"✨ {data['name']}'s Info",
        description=f"Here's what we know about {data['name']}.",
        color=discord.Color.from_str(f"#{combo_data.get('hex_color', '000000').lstrip('#')}")
    )
    embed.set_image(url="attachment://profile_card.png")
    embed.set_footer(text=f"Requested by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)

    await interaction.followup.send(embed=embed, file=discord_file)

if __name__ == "__main__":
    BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN") # replace with your own bot token from Discord Dev Portal!
    if not BOT_TOKEN:
        print("❌ CRITICAL ERROR: 'DISCORD_BOT_TOKEN' environment variable is missing!")
        sys.exit(1)

    bot.run(BOT_TOKEN) # replace with your own bot token from Discord Dev Portal!

# devxous project , est.2026 !