import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import datetime
from io import BytesIO
import html
import aiohttp
from PIL import Image, ImageDraw, ImageFont
import requests

# Bot setup
intents = discord.Intents.all()
bot = commands.Bot(command_prefix='!', intents=intents)

# Configuration
TICKET_CATEGORY_ID = 1430530577722769469
SUPPORT_ROLE_ID = 1430530223530704967
LOG_CHANNEL_ID = 1430532350604873728
WELCOME_CHANNEL_ID = 1430526074722455663
MEMBER_ROLES = [1430527525263638619, 1430530111094132857, 1450140111659602173]  # ADDED NEW ROLE
MEMBER_ROLE_ID = 1430527525263638619
LEADERSHIP_ROLE_ID = 1430530223530704967
RSO_MEMBER_ROLE_ID = 1432366200847077386

# Store claimed tickets and transcript data
claimed_tickets = {}
ticket_transcripts = {}
warnings = {}  # Store warnings: {user_id: [warning1, warning2, ...]}

def has_leadership_role():
    async def predicate(interaction: discord.Interaction):
        leadership_role = interaction.guild.get_role(LEADERSHIP_ROLE_ID)
        if leadership_role and leadership_role in interaction.user.roles:
            return True
        await interaction.response.send_message("❌ You don't have permission to use this command! Leadership role required.", ephemeral=True)
        return False
    return app_commands.check(predicate)

def has_support_role():
    async def predicate(interaction: discord.Interaction):
        support_role = interaction.guild.get_role(SUPPORT_ROLE_ID)
        if support_role and support_role in interaction.user.roles:
            return True
        await interaction.response.send_message("You don't have permission to use this command!", ephemeral=True)
        return False
    return app_commands.check(predicate)

# ===============================
# ENHANCED LOGGING SYSTEM
# ===============================

@bot.event
async def on_message_delete(message):
    """Log when a message is deleted"""
    if message.author.bot:
        return
    
    embed = discord.Embed(
        title="🗑️ Message Deleted",
        color=discord.Color.red(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Author", value=message.author.mention, inline=True)
    embed.add_field(name="Channel", value=message.channel.mention, inline=True)
    embed.add_field(name="Content", value=message.content or "*No text content*", inline=False)
    
    if message.attachments:
        embed.add_field(name="Attachments", value=f"{len(message.attachments)} attachment(s)", inline=True)
    
    if message.reference and message.reference.resolved:
        replied_to = message.reference.resolved
        embed.add_field(name="Replied To", value=f"[Jump to message]({replied_to.jump_url})", inline=True)
    
    await send_log(embed)

@bot.event
async def on_message_edit(before, after):
    """Log when a message is edited"""
    if before.author.bot or before.content == after.content:
        return
    
    embed = discord.Embed(
        title="✏️ Message Edited",
        color=discord.Color.blue(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Author", value=before.author.mention, inline=True)
    embed.add_field(name="Channel", value=before.channel.mention, inline=True)
    embed.add_field(name="Before", value=before.content[:1024] or "*No text content*", inline=False)
    embed.add_field(name="After", value=after.content[:1024] or "*No text content*", inline=False)
    embed.add_field(name="Message Link", value=f"[Jump to Message]({after.jump_url})", inline=True)
    
    await send_log(embed)

@bot.event
async def on_member_join(member):
    """Log when a member joins and send welcome message"""
    # Send welcome message
    await send_welcome_message(member)
    
    # Log member join
    await log_action(
        title="✅ Member Joined",
        description=f"{member.mention} ({member.id}) joined the server",
        color=discord.Color.green(),
        member=member
    )

@bot.event
async def on_member_remove(member):
    """Log when a member leaves"""
    await log_action(
        title="🚪 Member Left",
        description=f"{member.mention} ({member.id}) left the server",
        color=discord.Color.orange(),
        member=member
    )

@bot.event
async def on_member_ban(guild, user):
    """Log when a member is banned"""
    await log_action(
        title="🔨 Member Banned",
        description=f"{user.mention} ({user.id}) was banned from the server",
        color=discord.Color.red(),
        member=user
    )

@bot.event
async def on_member_unban(guild, user):
    """Log when a member is unbanned"""
    await log_action(
        title="🔓 Member Unbanned",
        description=f"{user.mention} ({user.id}) was unbanned from the server",
        color=discord.Color.green(),
        member=user
    )

@bot.event
async def on_member_update(before, after):
    """Log when a member's roles are updated"""
    if before.roles != after.roles:
        added_roles = set(after.roles) - set(before.roles)
        removed_roles = set(before.roles) - set(after.roles)
        
        if added_roles or removed_roles:
            embed = discord.Embed(
                title="🎭 Member Roles Updated",
                color=discord.Color.purple(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            embed.add_field(name="Member", value=after.mention, inline=True)
            
            if added_roles:
                embed.add_field(name="Roles Added", value=", ".join([role.mention for role in added_roles]), inline=False)
            if removed_roles:
                embed.add_field(name="Roles Removed", value=", ".join([role.mention for role in removed_roles]), inline=False)
            
            await send_log(embed)

@bot.event
async def on_user_update(before, after):
    """Log when a user updates their username or avatar"""
    if before.name != after.name or before.discriminator != after.discriminator:
        embed = discord.Embed(
            title="👤 Username Updated",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="Before", value=f"{before.name}#{before.discriminator}", inline=True)
        embed.add_field(name="After", value=f"{after.name}#{after.discriminator}", inline=True)
        await send_log(embed)

@bot.event
async def on_guild_channel_create(channel):
    """Log when a channel is created"""
    embed = discord.Embed(
        title="📁 Channel Created",
        color=discord.Color.green(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Channel", value=channel.mention, inline=True)
    embed.add_field(name="Type", value=str(channel.type).title(), inline=True)
    embed.add_field(name="Category", value=channel.category.name if channel.category else "None", inline=True)
    
    await send_log(embed)

@bot.event
async def on_guild_channel_delete(channel):
    """Log when a channel is deleted"""
    embed = discord.Embed(
        title="🗑️ Channel Deleted",
        color=discord.Color.red(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Channel", value=channel.name, inline=True)
    embed.add_field(name="Type", value=str(channel.type).title(), inline=True)
    embed.add_field(name="Category", value=channel.category.name if channel.category else "None", inline=True)
    
    await send_log(embed)

@bot.event
async def on_guild_channel_update(before, after):
    """Log when a channel is updated"""
    if before.name != after.name or before.topic != after.topic:
        embed = discord.Embed(
            title="⚙️ Channel Updated",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="Channel", value=after.mention, inline=True)
        
        if before.name != after.name:
            embed.add_field(name="Name Changed", value=f"{before.name} → {after.name}", inline=False)
        if before.topic != after.topic:
            old_topic = before.topic or "No topic"
            new_topic = after.topic or "No topic"
            embed.add_field(name="Topic Changed", value=f"**Before:** {old_topic}\n**After:** {new_topic}", inline=False)
        
        await send_log(embed)

@bot.event
async def on_guild_role_create(role):
    """Log when a role is created"""
    embed = discord.Embed(
        title="🆕 Role Created",
        color=discord.Color.green(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Role", value=role.mention, inline=True)
    embed.add_field(name="Color", value=str(role.color), inline=True)
    embed.add_field(name="Permissions", value=str(role.permissions.value), inline=False)
    
    await send_log(embed)

@bot.event
async def on_guild_role_delete(role):
    """Log when a role is deleted"""
    embed = discord.Embed(
        title="🗑️ Role Deleted",
        color=discord.Color.red(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    embed.add_field(name="Role Name", value=role.name, inline=True)
    embed.add_field(name="Color", value=str(role.color), inline=True)
    
    await send_log(embed)

@bot.event
async def on_guild_role_update(before, after):
    """Log when a role is updated"""
    if before.name != after.name or before.color != after.color or before.permissions != after.permissions:
        embed = discord.Embed(
            title="⚙️ Role Updated",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="Role", value=after.mention, inline=True)
        
        if before.name != after.name:
            embed.add_field(name="Name Changed", value=f"{before.name} → {after.name}", inline=False)
        if before.color != after.color:
            embed.add_field(name="Color Changed", value=f"{before.color} → {after.color}", inline=False)
        if before.permissions != after.permissions:
            embed.add_field(name="Permissions Changed", value="Yes", inline=True)
        
        await send_log(embed)

@bot.event
async def on_voice_state_update(member, before, after):
    """Log voice channel activity"""
    if before.channel != after.channel:
        embed = discord.Embed(
            title="🎤 Voice Channel Update",
            color=discord.Color.purple(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="Member", value=member.mention, inline=True)
        
        if not before.channel and after.channel:
            embed.add_field(name="Action", value="Joined", inline=True)
            embed.add_field(name="Channel", value=after.channel.name, inline=True)
        elif before.channel and not after.channel:
            embed.add_field(name="Action", value="Left", inline=True)
            embed.add_field(name="Channel", value=before.channel.name, inline=True)
        elif before.channel and after.channel:
            embed.add_field(name="Action", value="Moved", inline=True)
            embed.add_field(name="From", value=before.channel.name, inline=True)
            embed.add_field(name="To", value=after.channel.name, inline=True)
        
        await send_log(embed)

# ===============================
# WELCOME MESSAGE WITH IMAGE
# ===============================

async def create_welcome_image(member):
    """Create a welcome image with member's avatar and server info"""
    try:
        # Create a blank image with discord dark theme background
        width, height = 800, 300
        background = Image.new('RGB', (width, height), color=(47, 49, 54))
        draw = ImageDraw.Draw(background)
        
        # Try to load fonts, fallback to default if not available
        try:
            # Try to use Arial font
            title_font = ImageFont.truetype("arial.ttf", 40)
            text_font = ImageFont.truetype("arial.ttf", 24)
        except:
            # Fallback to default font
            title_font = ImageFont.load_default()
            text_font = ImageFont.load_default()
        
        # Draw welcome text
        draw.text((width//2, 80), f"Welcome {member.name}!", fill=(255, 255, 255), font=title_font, anchor="mm")
        draw.text((width//2, 140), f"to {member.guild.name}", fill=(114, 137, 218), font=text_font, anchor="mm")
        draw.text((width//2, 180), f"Member #{member.guild.member_count}", fill=(170, 170, 170), font=text_font, anchor="mm")
        
        # Add member avatar if available
        try:
            # Get member avatar
            avatar_url = member.display_avatar.url
            
            async with aiohttp.ClientSession() as session:
                async with session.get(avatar_url) as response:
                    avatar_data = await response.read()
            
            # Open and process avatar
            avatar = Image.open(BytesIO(avatar_data))
            avatar = avatar.resize((80, 80))
            
            # Create circular mask for avatar
            mask = Image.new('L', (80, 80), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.ellipse((0, 0, 80, 80), fill=255)
            
            # Apply circular mask to avatar
            circular_avatar = Image.new('RGBA', (80, 80), (0, 0, 0, 0))
            circular_avatar.paste(avatar, (0, 0), mask)
            
            # Paste avatar on background
            background.paste(circular_avatar, (width//2 - 40, 20), circular_avatar)
            
        except Exception as e:
            print(f"❌ Error adding avatar to welcome image: {e}")
            # Draw a simple circle if avatar fails
            draw.ellipse((width//2 - 40, 20, width//2 + 40, 100), outline=(114, 137, 218), width=3)
        
        # Save image to bytes
        image_buffer = BytesIO()
        background.save(image_buffer, format='PNG')
        image_buffer.seek(0)
        
        return image_buffer
        
    except Exception as e:
        print(f"❌ Error creating welcome image: {e}")
        return None

async def send_welcome_message(member):
    """Send welcome message when a member joins"""
    welcome_channel = bot.get_channel(WELCOME_CHANNEL_ID)
    
    if welcome_channel:
        try:
            # Create welcome image
            welcome_image = await create_welcome_image(member)
            
            if welcome_image:
                # Create file from image buffer
                file = discord.File(welcome_image, filename="welcome.png")
                
                # Create embed
                embed = discord.Embed(
                    title=f"🎉 Welcome to {member.guild.name}!",
                    description=f"Hello {member.mention}! We're excited to have you here.\n\n"
                              f"• Please read the rules in <#rules>\n"
                              f"• Get your roles in <#roles>\n"
                              f"• Introduce yourself in <#introductions>",
                    color=discord.Color.green(),
                    timestamp=datetime.datetime.now(datetime.UTC)
                )
                embed.set_image(url="attachment://welcome.png")
                embed.set_footer(text=f"Member #{member.guild.member_count} | Joined")
                
                await welcome_channel.send(embed=embed, file=file)
            else:
                # Fallback to simple embed if image generation fails
                embed = discord.Embed(
                    title=f"🎉 Welcome {member.name}!",
                    description=f"Hello {member.mention}! Welcome to **{member.guild.name}**!\n\n"
                              f"We're excited to have you as our **#{member.guild.member_count}** member!",
                    color=discord.Color.green(),
                    timestamp=datetime.datetime.now(datetime.UTC)
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text="We're glad you're here!")
                
                await welcome_channel.send(embed=embed)
                
        except Exception as e:
            print(f"❌ Error sending welcome message: {e}")
            # Ultra simple fallback
            await welcome_channel.send(f"🎉 Welcome {member.mention} to **{member.guild.name}**! 🎉")

# ===============================
# STAFF COMMANDS
# ===============================

@bot.tree.command(name="say", description="Send a message as the bot")
@has_leadership_role()
@app_commands.describe(
    message="The message to send",
    channel="The channel to send the message in (optional)",
    embed="Whether to send as an embed (default: true)"
)
async def say_command(interaction: discord.Interaction, message: str, channel: discord.TextChannel = None, embed: bool = True):
    """Send a message as the bot"""
    try:
        # Use specified channel or current channel
        target_channel = channel or interaction.channel
        
        # Check if bot has permission to send messages in target channel
        if not target_channel.permissions_for(interaction.guild.me).send_messages:
            await interaction.response.send_message("❌ I don't have permission to send messages in that channel!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        if embed:
            # Create embed message
            embed_msg = discord.Embed(
                description=message,
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            embed_msg.set_footer(text=f"Sent by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            
            await target_channel.send(embed=embed_msg)
        else:
            # Send as plain message
            await target_channel.send(message)
        
        await interaction.followup.send(f"✅ Message sent in {target_channel.mention}!", ephemeral=True)
        
        # Log the say command usage
        await log_action(
            title="Say Command Used",
            description=f"{interaction.user.mention} used say command in {target_channel.mention}\n**Message:** {message[:100]}{'...' if len(message) > 100 else ''}",
            color=discord.Color.blue(),
            member=interaction.user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error sending message: {str(e)}", ephemeral=True)

@bot.tree.command(name="announce", description="Make an announcement with a title")
@has_leadership_role()
@app_commands.describe(
    title="The announcement title",
    message="The announcement message",
    channel="The channel to send the announcement in (optional)",
    color="The embed color (optional)"
)
async def announce_command(interaction: discord.Interaction, title: str, message: str, channel: discord.TextChannel = None, color: str = None):
    """Make an announcement with a title"""
    try:
        # Use specified channel or current channel
        target_channel = channel or interaction.channel
        
        # Check if bot has permission to send messages in target channel
        if not target_channel.permissions_for(interaction.guild.me).send_messages:
            await interaction.response.send_message("❌ I don't have permission to send messages in that channel!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Parse color
        embed_color = discord.Color.blue()
        if color:
            color_mapping = {
                "red": discord.Color.red(),
                "green": discord.Color.green(),
                "blue": discord.Color.blue(),
                "yellow": discord.Color.yellow(),
                "orange": discord.Color.orange(),
                "purple": discord.Color.purple(),
                "pink": discord.Color.from_rgb(255, 105, 180),
                "gold": discord.Color.gold()
            }
            embed_color = color_mapping.get(color.lower(), discord.Color.blue())
        
        # Create announcement embed
        embed = discord.Embed(
            title=title,
            description=message,
            color=embed_color,
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Announcement by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
        
        await target_channel.send(embed=embed)
        await interaction.followup.send(f"✅ Announcement sent in {target_channel.mention}!", ephemeral=True)
        
        # Log the announcement
        await log_action(
            title="Announcement Made",
            description=f"{interaction.user.mention} made an announcement in {target_channel.mention}\n**Title:** {title}",
            color=embed_color,
            member=interaction.user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error making announcement: {str(e)}", ephemeral=True)

@bot.tree.command(name="warn", description="Warn a member for rule violation")
@has_leadership_role()
@app_commands.describe(
    user="The user to warn",
    reason="Reason for the warning",
    severity="Severity level of the warning"
)
async def warn_user(interaction: discord.Interaction, user: discord.Member, reason: str, severity: str = "Low"):
    """Warn a member for rule violation"""
    try:
        # Check if trying to warn yourself
        if user == interaction.user:
            await interaction.response.send_message("❌ You cannot warn yourself!", ephemeral=True)
            return
        
        # Check if trying to warn the bot
        if user == bot.user:
            await interaction.response.send_message("❌ You cannot warn the bot!", ephemeral=True)
            return
        
        # Check hierarchy
        if interaction.user.top_role.position <= user.top_role.position:
            await interaction.response.send_message("❌ You cannot warn someone with a higher or equal role!", ephemeral=True)
            return
        
        # Validate severity
        valid_severities = ["Low", "Medium", "High", "Critical"]
        if severity not in valid_severities:
            await interaction.response.send_message("❌ Invalid severity! Use: Low, Medium, High, or Critical", ephemeral=True)
            return
        
        # Initialize warnings for user if not exists
        if user.id not in warnings:
            warnings[user.id] = []
        
        # Create warning data
        warning_data = {
            "reason": reason,
            "severity": severity,
            "warned_by": interaction.user.id,
            "warned_at": datetime.datetime.now(datetime.UTC),
            "warning_id": len(warnings[user.id]) + 1
        }
        
        # Add warning
        warnings[user.id].append(warning_data)
        
        # Create embed for warning
        embed = discord.Embed(
            title="⚠️ User Warned",
            description=f"**User:** {user.mention} ({user.id})\n**Reason:** {reason}\n**Severity:** {severity}\n**Warning ID:** #{warning_data['warning_id']}",
            color=discord.Color.orange(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="Total Warnings", value=str(len(warnings[user.id])), inline=True)
        embed.set_footer(text=f"Warned by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Try to DM the user - ADDED DM NOTIFICATION
        try:
            dm_embed = discord.Embed(
                title="⚠️ You have been warned",
                description=f"You have received a warning in **{interaction.guild.name}**",
                color=discord.Color.orange(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.add_field(name="Severity", value=severity, inline=True)
            dm_embed.add_field(name="Warning ID", value=f"#{warning_data['warning_id']}", inline=True)
            dm_embed.add_field(name="Total Warnings", value=str(len(warnings[user.id])), inline=True)
            dm_embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
            dm_embed.set_footer(text="Please follow the server rules to avoid further action")
            
            await user.send(embed=dm_embed)
        except:
            await interaction.followup.send("❌ Could not send DM to user. They may have DMs disabled.", ephemeral=True)
        
        # Log the warning
        await log_action(
            title="Member Warned",
            description=f"{user.mention} was warned by {interaction.user.mention}\n**Reason:** {reason}\n**Severity:** {severity}\n**Total Warnings:** {len(warnings[user.id])}",
            color=discord.Color.orange(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error warning user: {str(e)}", ephemeral=True)

@bot.tree.command(name="warnings", description="View warnings for a user")
@has_leadership_role()
@app_commands.describe(user="The user to view warnings for")
async def view_warnings(interaction: discord.Interaction, user: discord.Member):
    """View warnings for a specific user"""
    try:
        if user.id not in warnings or not warnings[user.id]:
            embed = discord.Embed(
                title="📝 User Warnings",
                description=f"{user.mention} has no warnings.",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            await interaction.response.send_message(embed=embed)
            return
        
        user_warnings = warnings[user.id]
        
        embed = discord.Embed(
            title=f"📝 Warnings for {user.display_name}",
            description=f"Total Warnings: **{len(user_warnings)}**",
            color=discord.Color.orange(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        
        for warning in user_warnings[-10:]:  # Show last 10 warnings
            warned_by = interaction.guild.get_member(warning['warned_by'])
            warned_by_name = warned_by.display_name if warned_by else "Unknown"
            
            embed.add_field(
                name=f"Warning #{warning['warning_id']} - {warning['severity']}",
                value=f"**Reason:** {warning['reason']}\n**By:** {warned_by_name}\n**Date:** <t:{int(warning['warned_at'].timestamp())}:R>",
                inline=False
            )
        
        embed.set_footer(text=f"Requested by {interaction.user.display_name}")
        
        await interaction.response.send_message(embed=embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error viewing warnings: {str(e)}", ephemeral=True)

@bot.tree.command(name="clearwarnings", description="Clear all warnings for a user")
@has_leadership_role()
@app_commands.describe(user="The user to clear warnings for")
async def clear_warnings(interaction: discord.Interaction, user: discord.Member):
    """Clear all warnings for a specific user"""
    try:
        if user.id not in warnings or not warnings[user.id]:
            await interaction.response.send_message(f"❌ {user.mention} has no warnings to clear.", ephemeral=True)
            return
        
        warning_count = len(warnings[user.id])
        del warnings[user.id]
        
        embed = discord.Embed(
            title="✅ Warnings Cleared",
            description=f"Cleared **{warning_count}** warnings for {user.mention}",
            color=discord.Color.green(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Cleared by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the warning clearance
        await log_action(
            title="Warnings Cleared",
            description=f"All warnings cleared for {user.mention} by {interaction.user.mention}\n**Warnings Removed:** {warning_count}",
            color=discord.Color.green(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error clearing warnings: {str(e)}", ephemeral=True)

@bot.tree.command(name="staffhelp", description="Get help with staff commands")
@has_leadership_role()
async def staff_help(interaction: discord.Interaction):
    """Display help for staff commands"""
    embed = discord.Embed(
        title="🛠️ Staff Commands Help",
        description="Here are all the available staff commands:",
        color=discord.Color.blue(),
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    
    # Moderation Commands
    embed.add_field(
        name="🔨 Moderation Commands",
        value=(
            "`/ban` - Ban a member\n"
            "`/kick` - Kick a member\n"
            "`/timeout` - Timeout a member\n"
            "`/untimeout` - Remove timeout\n"
            "`/warn` - Warn a member\n"
            "`/warnings` - View warnings\n"
            "`/clearwarnings` - Clear warnings\n"
            "`/purge` - Delete messages\n"
            "`/slowmode` - Set slowmode\n"
            "`/lock` - Lock channel\n"
            "`/unlock` - Unlock channel"
        ),
        inline=False
    )
    
    # Management Commands
    embed.add_field(
        name="👥 Management Commands",
        value=(
            "`/member` - Add roles to member\n"
            "`/members` - List members\n"
            "`/leadership` - List leadership\n"
            "`/rsomembers` - List RSO members"
        ),
        inline=False
    )
    
    # Utility Commands
    embed.add_field(
        name="📢 Utility Commands",
        value=(
            "`/say` - Send message as bot\n"
            "`/announce` - Make announcement\n"
            "`/setup_tickets` - Setup tickets\n"
            "`/close` - Close ticket"
        ),
        inline=False
    )
    
    # Information
    embed.add_field(
        name="ℹ️ Information",
        value=(
            "• All commands require leadership role\n"
            "• Use reasons for all actions\n"
            "• Check user hierarchy before moderation\n"
            "• Logs are sent to the log channel"
        ),
        inline=False
    )
    
    embed.set_footer(text=f"Requested by {interaction.user.display_name}")
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ===============================
# RSO MEMBERS COMMAND
# ===============================

@bot.tree.command(name="rsomembers", description="List all members with the RSO member role")
async def list_rso_members(interaction: discord.Interaction):
    """List all members who have the RSO member role (1432366200847077386)"""
    try:
        rso_role = interaction.guild.get_role(RSO_MEMBER_ROLE_ID)
        if not rso_role:
            await interaction.response.send_message("❌ RSO member role not found!", ephemeral=True)
            return
        
        # Get all members with the role
        members_with_role = [member for member in interaction.guild.members if rso_role in member.roles]
        
        if not members_with_role:
            embed = discord.Embed(
                title="🎓 RSO Members List",
                description="No members found with the RSO member role.",
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            await interaction.response.send_message(embed=embed)
            return
        
        # Sort members alphabetically
        members_with_role.sort(key=lambda x: x.display_name.lower())
        
        # Create embed
        embed = discord.Embed(
            title="🎓 RSO Members List",
            description=f"All members with {rso_role.mention} role",
            color=discord.Color.purple(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        
        # Add member list (split into chunks if too long)
        member_list = []
        for member in members_with_role:
            member_list.append(f"{member.mention} ({member.display_name})")
        
        # Split into chunks of 20 to avoid field value limits
        chunk_size = 20
        for i in range(0, len(member_list), chunk_size):
            chunk = member_list[i:i + chunk_size]
            field_name = f"RSO Members ({i+1}-{min(i+chunk_size, len(member_list))})"
            embed.add_field(
                name=field_name,
                value="\n".join(chunk) if chunk else "No members",
                inline=False
            )
        
        embed.set_footer(text=f"Total RSO Members: {len(members_with_role)}")
        
        await interaction.response.send_message(embed=embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error listing RSO members: {str(e)}", ephemeral=True)

# ===============================
# TICKET SYSTEM
# ===============================

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="Create Ticket", style=discord.ButtonStyle.primary, custom_id="create_ticket")
    async def create_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        
        category = bot.get_channel(TICKET_CATEGORY_ID)
        if not category:
            await interaction.followup.send("Ticket category not found!", ephemeral=True)
            return
        
        # Check if user already has an open ticket
        for channel in category.channels:
            if channel.name == f"ticket-{interaction.user.name}":
                await interaction.followup.send("You already have an open ticket!", ephemeral=True)
                return
        
        # Create ticket channel
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        
        support_role = interaction.guild.get_role(SUPPORT_ROLE_ID)
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        ticket_channel = await category.create_text_channel(
            name=f"ticket-{interaction.user.name}",
            topic=f"Ticket created by {interaction.user.mention} | ID: {interaction.user.id}",
            reason=f"Ticket creation by {interaction.user}",
            overwrites=overwrites
        )
        
        # Initialize transcript data
        ticket_transcripts[ticket_channel.id] = {
            'creator': interaction.user,
            'created_at': datetime.datetime.now(datetime.UTC),
            'claimed_by': None,
            'closed_by': None,
            'closed_at': None
        }
        
        # Send initial message
        embed = discord.Embed(
            title="Ticket Created",
            description=f"Hello {interaction.user.mention}!\n\nSupport will be with you shortly.\nUse `/close` to close this ticket.",
            color=discord.Color.green(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Created by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        view = TicketManagementView()
        await ticket_channel.send(embed=embed, view=view)
        await interaction.followup.send(f"Ticket created: {ticket_channel.mention}", ephemeral=True)
        
        # Log ticket creation
        await log_action(
            title="Ticket Created",
            description=f"Ticket created by {interaction.user.mention} in {ticket_channel.mention}",
            color=discord.Color.green(),
            member=interaction.user
        )

class TicketManagementView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="Claim Ticket", style=discord.ButtonStyle.success, custom_id="claim_ticket")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id in claimed_tickets:
            await interaction.response.send_message("This ticket is already claimed!", ephemeral=True)
            return
        
        # Check if user has support role
        support_role = interaction.guild.get_role(SUPPORT_ROLE_ID)
        if support_role not in interaction.user.roles:
            await interaction.response.send_message("You don't have permission to claim tickets!", ephemeral=True)
            return
        
        claimed_tickets[interaction.channel.id] = interaction.user
        if interaction.channel.id in ticket_transcripts:
            ticket_transcripts[interaction.channel.id]['claimed_by'] = interaction.user
        
        embed = discord.Embed(
            title="Ticket Claimed",
            description=f"This ticket has been claimed by {interaction.user.mention}",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Claimed by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Update channel name
        await interaction.channel.edit(name=f"claimed-{interaction.channel.name}")
        
        # Log ticket claim
        await log_action(
            title="Ticket Claimed",
            description=f"Ticket {interaction.channel.mention} claimed by {interaction.user.mention}",
            color=discord.Color.blue(),
            member=interaction.user
        )
    
    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.danger, custom_id="close_ticket")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Check if user has permission to close
        support_role = interaction.guild.get_role(SUPPORT_ROLE_ID)
        ticket_creator = ticket_transcripts.get(interaction.channel.id, {}).get('creator')
        
        if support_role not in interaction.user.roles and interaction.user != ticket_creator:
            await interaction.response.send_message("You don't have permission to close this ticket!", ephemeral=True)
            return
        
        await interaction.response.send_message("📝 Closing ticket and generating transcript...")
        
        # Set close information BEFORE generating transcript
        if interaction.channel.id in ticket_transcripts:
            ticket_transcripts[interaction.channel.id]['closed_by'] = interaction.user
            ticket_transcripts[interaction.channel.id]['closed_at'] = datetime.datetime.now(datetime.UTC)
        
        # Generate transcript content first
        transcript_content = await generate_transcript_content(interaction.channel)
        
        if not transcript_content:
            await interaction.followup.send("❌ Failed to generate transcript. Closing ticket without transcript.", ephemeral=True)
        else:
            await interaction.followup.send("✅ Transcript generated successfully!", ephemeral=True)
        
        # Store channel info before deletion
        channel_name = interaction.channel.name
        ticket_creator = ticket_transcripts.get(interaction.channel.id, {}).get('creator')
        claimed_by = claimed_tickets.get(interaction.channel.id)
        
        # Create separate file objects for each destination
        log_file = create_transcript_file(transcript_content, channel_name)
        dm_file = create_transcript_file(transcript_content, channel_name) if transcript_content else None
        
        # Send transcript to log channel
        log_channel = bot.get_channel(LOG_CHANNEL_ID)
        if log_channel and log_file:
            try:
                embed = discord.Embed(
                    title="🎫 Ticket Closed - Transcript",
                    description=f"**Ticket:** {channel_name}\n**Closed by:** {interaction.user.mention}",
                    color=discord.Color.red(),
                    timestamp=datetime.datetime.now(datetime.UTC)
                )
                embed.add_field(name="Creator", value=ticket_creator.mention if ticket_creator else "Unknown", inline=True)
                embed.add_field(name="Claimed By", value=claimed_by.mention if claimed_by else "Not claimed", inline=True)
                embed.add_field(name="Duration", value=f"<t:{int(datetime.datetime.now(datetime.UTC).timestamp())}:R>", inline=True)
                
                # Send the file
                message = await log_channel.send(embed=embed, file=log_file)
                print(f"✅ Transcript sent to log channel: {LOG_CHANNEL_ID}, Message ID: {message.id}")
            except Exception as e:
                print(f"❌ Error sending transcript to log channel: {e}")
                await interaction.followup.send(f"❌ Error sending transcript to log channel: {e}", ephemeral=True)
        elif log_channel:
            embed = discord.Embed(
                title="🎫 Ticket Closed (No Transcript)",
                description=f"**Ticket:** {channel_name}\n**Closed by:** {interaction.user.mention}",
                color=discord.Color.orange(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            await log_channel.send(embed=embed)
        
        # Send transcript to ticket creator
        if ticket_creator and dm_file:
            try:
                dm_embed = discord.Embed(
                    title="🎫 Ticket Transcript",
                    description=f"Here is the transcript for your ticket in **{interaction.guild.name}**",
                    color=discord.Color.blue(),
                    timestamp=datetime.datetime.now(datetime.UTC)
                )
                dm_embed.add_field(name="Ticket", value=channel_name, inline=True)
                dm_embed.add_field(name="Closed By", value=interaction.user.mention, inline=True)
                dm_embed.add_field(name="Closed At", value=f"<t:{int(datetime.datetime.now(datetime.UTC).timestamp())}:F>", inline=True)
                dm_embed.set_footer(text="Thank you for contacting support!")
                
                await ticket_creator.send(embed=dm_embed, file=dm_file)
                print(f"✅ Transcript sent to user DMs: {ticket_creator}")
            except Exception as e:
                print(f"❌ Failed to send transcript to user DMs: {e}")
                # Try to notify in the ticket channel before deletion
                await interaction.followup.send(f"❌ Could not send transcript to {ticket_creator.mention}'s DMs. They may have DMs disabled.", ephemeral=True)
        
        # Clean up
        if interaction.channel.id in claimed_tickets:
            del claimed_tickets[interaction.channel.id]
        if interaction.channel.id in ticket_transcripts:
            del ticket_transcripts[interaction.channel.id]
        
        # Delete ticket channel after a short delay
        await asyncio.sleep(3)
        await interaction.channel.delete()

def create_transcript_file(html_content, channel_name):
    """Create a Discord file from HTML content"""
    if not html_content:
        return None
    
    try:
        # Create file in memory
        filename = f"transcript-{channel_name}.html"
        
        # Write to bytes buffer
        file_buffer = BytesIO()
        file_buffer.write(html_content.encode('utf-8'))
        file_buffer.seek(0)
        
        # Create discord file
        file = discord.File(file_buffer, filename=filename)
        
        print(f"✅ Created transcript file: {filename} ({len(html_content)} bytes)")
        return file
        
    except Exception as e:
        print(f"❌ Error creating transcript file: {e}")
        return None

async def generate_transcript_content(channel):
    """Generate HTML transcript content (without creating file objects)"""
    try:
        print(f"📄 Starting transcript generation for channel: {channel.name} ({channel.id})")
        
        # Collect all messages with error handling
        messages = []
        try:
            async for message in channel.history(limit=1000, oldest_first=True):
                messages.append(message)
            print(f"📨 Successfully collected {len(messages)} messages")
        except Exception as e:
            print(f"❌ Error collecting message history: {e}")
            return None
        
        # Get ticket info
        ticket_info = ticket_transcripts.get(channel.id, {})
        creator = ticket_info.get('creator', 'Unknown')
        created_at = ticket_info.get('created_at', datetime.datetime.now(datetime.UTC))
        claimed_by = ticket_info.get('claimed_by', 'Not claimed')
        closed_by = ticket_info.get('closed_by', 'Unknown')
        closed_at = ticket_info.get('closed_at', datetime.datetime.now(datetime.UTC))
        
        # Format dates safely
        created_at_str = created_at.strftime('%Y-%m-%d %H:%M:%S UTC') if created_at else "Unknown"
        closed_at_str = closed_at.strftime('%Y-%m-%d %H:%M:%S UTC') if closed_at else "Unknown"
        
        # Build HTML content
        html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Ticket Transcript - {html.escape(channel.name)}</title>
    <style>
        body {{ 
            font-family: Arial, sans-serif; 
            margin: 20px; 
            background: #2f3136; 
            color: #ffffff; 
            line-height: 1.4;
        }}
        .header {{
            text-align: center;
            border-bottom: 2px solid #40444b;
            padding-bottom: 20px;
            margin-bottom: 20px;
        }}
        .info-grid {{
            background: #40444b;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 20px;
        }}
        .info-item {{
            margin: 5px 0;
        }}
        .info-label {{
            font-weight: bold;
            color: #7289da;
        }}
        .message {{
            padding: 10px;
            margin: 10px 0;
            background: #40444b;
            border-radius: 5px;
            border-left: 4px solid #7289da;
        }}
        .author {{
            font-weight: bold;
            color: #7289da;
        }}
        .timestamp {{
            color: #72767d;
            font-size: 0.8em;
        }}
        .content {{
            margin: 5px 0;
            word-wrap: break-word;
        }}
        .attachments {{
            margin-top: 5px;
        }}
        .attachment {{
            color: #00b0f4;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>🎫 Ticket Transcript</h1>
        <h2>{html.escape(channel.name)}</h2>
    </div>
    
    <div class="info-grid">
        <div class="info-item">
            <span class="info-label">Channel:</span> {html.escape(channel.name)}
        </div>
        <div class="info-item">
            <span class="info-label">Created:</span> {created_at_str}
        </div>
        <div class="info-item">
            <span class="info-label">Creator:</span> {html.escape(str(creator))}
        </div>
        <div class="info-item">
            <span class="info-label">Claimed By:</span> {html.escape(str(claimed_by))}
        </div>
        <div class="info-item">
            <span class="info-label">Closed By:</span> {html.escape(str(closed_by))}
        </div>
        <div class="info-item">
            <span class="info-label">Closed:</span> {closed_at_str}
        </div>
    </div>
    
    <div class="messages">
        <h3>Conversation History ({len(messages)} messages)</h3>
"""
        
        # Add messages to HTML
        for message in messages:
            timestamp = message.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')
            author = html.escape(str(message.author))
            content = html.escape(message.content) if message.content else "[No content]"
            
            html_content += f"""
        <div class="message">
            <div class="author">{author}</div>
            <div class="timestamp">{timestamp}</div>
            <div class="content">{content}</div>
"""
            
            # Handle attachments
            if message.attachments:
                html_content += '<div class="attachments">'
                for attachment in message.attachments:
                    html_content += f'<div class="attachment">📎 {html.escape(attachment.filename)}</div>'
                html_content += '</div>'
            
            html_content += '</div>'
        
        html_content += """
    </div>
</body>
</html>"""
        
        print(f"✅ Transcript content generated successfully: {len(html_content)} bytes")
        return html_content
        
    except Exception as e:
        print(f"❌ Error generating transcript content: {e}")
        import traceback
        traceback.print_exc()
        return None

# ===============================
# ADMIN COMMANDS (Keep all existing admin commands)
# ===============================

@bot.tree.command(name="ban", description="Ban a member from the server")
@has_leadership_role()
@app_commands.describe(
    user="The user to ban",
    reason="Reason for the ban",
    delete_message_days="Number of days of message history to delete (0-7)"
)
async def ban_user(interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided", delete_message_days: int = 0):
    """Ban a member from the server"""
    try:
        # Check if trying to ban yourself
        if user == interaction.user:
            await interaction.response.send_message("❌ You cannot ban yourself!", ephemeral=True)
            return
        
        # Check if trying to ban the bot
        if user == bot.user:
            await interaction.response.send_message("❌ You cannot ban the bot!", ephemeral=True)
            return
        
        # Check hierarchy
        if interaction.user.top_role.position <= user.top_role.position:
            await interaction.response.send_message("❌ You cannot ban someone with a higher or equal role!", ephemeral=True)
            return
        
        # Send DM notification to user before ban
        try:
            dm_embed = discord.Embed(
                title="🔨 You have been banned",
                description=f"You have been banned from **{interaction.guild.name}**",
                color=discord.Color.red(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
            dm_embed.add_field(name="Message History Deleted", value=f"{delete_message_days} days", inline=True)
            dm_embed.set_footer(text="This action is final")
            
            await user.send(embed=dm_embed)
            dm_sent = True
        except:
            dm_sent = False
        
        # Ban the user
        await user.ban(reason=f"{reason} | Banned by {interaction.user}", delete_message_days=delete_message_days)
        
        embed = discord.Embed(
            title="🔨 User Banned",
            description=f"**User:** {user.mention} ({user.id})\n**Reason:** {reason}\n**Deleted Messages:** {delete_message_days} days",
            color=discord.Color.red(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="DM Sent", value="✅ Yes" if dm_sent else "❌ No (User has DMs disabled)", inline=True)
        embed.set_footer(text=f"Banned by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the ban
        await log_action(
            title="Member Banned",
            description=f"{user.mention} was banned by {interaction.user.mention}\n**Reason:** {reason}\n**DM Sent:** {dm_sent}",
            color=discord.Color.red(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error banning user: {str(e)}", ephemeral=True)

@bot.tree.command(name="kick", description="Kick a member from the server")
@has_leadership_role()
@app_commands.describe(
    user="The user to kick",
    reason="Reason for the kick"
)
async def kick_user(interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided"):
    """Kick a member from the server"""
    try:
        # Check if trying to kick yourself
        if user == interaction.user:
            await interaction.response.send_message("❌ You cannot kick yourself!", ephemeral=True)
            return
        
        # Check if trying to kick the bot
        if user == bot.user:
            await interaction.response.send_message("❌ You cannot kick the bot!", ephemeral=True)
            return
        
        # Check hierarchy
        if interaction.user.top_role.position <= user.top_role.position:
            await interaction.response.send_message("❌ You cannot kick someone with a higher or equal role!", ephemeral=True)
            return
        
        # Send DM notification to user before kick
        try:
            dm_embed = discord.Embed(
                title="👢 You have been kicked",
                description=f"You have been kicked from **{interaction.guild.name}**",
                color=discord.Color.orange(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
            dm_embed.set_footer(text="You can rejoin the server with an invite")
            
            await user.send(embed=dm_embed)
            dm_sent = True
        except:
            dm_sent = False
        
        # Kick the user
        await user.kick(reason=f"{reason} | Kicked by {interaction.user}")
        
        embed = discord.Embed(
            title="👢 User Kicked",
            description=f"**User:** {user.mention} ({user.id})\n**Reason:** {reason}",
            color=discord.Color.orange(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="DM Sent", value="✅ Yes" if dm_sent else "❌ No (User has DMs disabled)", inline=True)
        embed.set_footer(text=f"Kicked by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the kick
        await log_action(
            title="Member Kicked",
            description=f"{user.mention} was kicked by {interaction.user.mention}\n**Reason:** {reason}\n**DM Sent:** {dm_sent}",
            color=discord.Color.orange(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error kicking user: {str(e)}", ephemeral=True)

@bot.tree.command(name="timeout", description="Timeout a member")
@has_leadership_role()
@app_commands.describe(
    user="The user to timeout",
    minutes="Duration in minutes (max 40320 = 28 days)",
    reason="Reason for the timeout"
)
async def timeout_user(interaction: discord.Interaction, user: discord.Member, minutes: int, reason: str = "No reason provided"):
    """Timeout a member for specified minutes"""
    try:
        # Check if trying to timeout yourself
        if user == interaction.user:
            await interaction.response.send_message("❌ You cannot timeout yourself!", ephemeral=True)
            return
        
        # Check if trying to timeout the bot
        if user == bot.user:
            await interaction.response.send_message("❌ You cannot timeout the bot!", ephemeral=True)
            return
        
        # Check hierarchy
        if interaction.user.top_role.position <= user.top_role.position:
            await interaction.response.send_message("❌ You cannot timeout someone with a higher or equal role!", ephemeral=True)
            return
        
        # Validate minutes
        if minutes <= 0 or minutes > 40320:  # 28 days max
            await interaction.response.send_message("❌ Timeout duration must be between 1 and 40320 minutes (28 days)!", ephemeral=True)
            return
        
        # Calculate timeout duration
        duration = datetime.timedelta(minutes=minutes)
        until = datetime.datetime.now(datetime.UTC) + duration
        
        # Send DM notification to user before timeout
        try:
            dm_embed = discord.Embed(
                title="⏰ You have been timed out",
                description=f"You have been timed out in **{interaction.guild.name}**",
                color=discord.Color.dark_orange(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.add_field(name="Duration", value=f"{minutes} minutes", inline=True)
            dm_embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
            dm_embed.add_field(name="Expires", value=f"<t:{int(until.timestamp())}:F>", inline=False)
            dm_embed.set_footer(text="You will be able to send messages again after the timeout expires")
            
            await user.send(embed=dm_embed)
            dm_sent = True
        except:
            dm_sent = False
        
        # Apply timeout
        await user.timeout(until, reason=f"{reason} | Timed out by {interaction.user}")
        
        embed = discord.Embed(
            title="⏰ User Timed Out",
            description=f"**User:** {user.mention} ({user.id})\n**Duration:** {minutes} minutes\n**Until:** <t:{int(until.timestamp())}:F>\n**Reason:** {reason}",
            color=discord.Color.dark_orange(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="DM Sent", value="✅ Yes" if dm_sent else "❌ No (User has DMs disabled)", inline=True)
        embed.set_footer(text=f"Timed out by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the timeout
        await log_action(
            title="Member Timed Out",
            description=f"{user.mention} was timed out by {interaction.user.mention}\n**Duration:** {minutes} minutes\n**Reason:** {reason}\n**DM Sent:** {dm_sent}",
            color=discord.Color.dark_orange(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error timing out user: {str(e)}", ephemeral=True)

@bot.tree.command(name="untimeout", description="Remove timeout from a member")
@has_leadership_role()
@app_commands.describe(
    user="The user to remove timeout from",
    reason="Reason for removing timeout"
)
async def untimeout_user(interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided"):
    """Remove timeout from a member"""
    try:
        # Check if user is not timed out
        if not user.is_timed_out():
            await interaction.response.send_message("❌ This user is not timed out!", ephemeral=True)
            return
        
        # Send DM notification to user
        try:
            dm_embed = discord.Embed(
                title="✅ Your timeout has been removed",
                description=f"Your timeout in **{interaction.guild.name}** has been removed",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
            dm_embed.set_footer(text="You can now send messages again")
            
            await user.send(embed=dm_embed)
            dm_sent = True
        except:
            dm_sent = False
        
        # Remove timeout
        await user.timeout(None, reason=f"{reason} | Timeout removed by {interaction.user}")
        
        embed = discord.Embed(
            title="✅ Timeout Removed",
            description=f"**User:** {user.mention} ({user.id})\n**Reason:** {reason}",
            color=discord.Color.green(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.add_field(name="DM Sent", value="✅ Yes" if dm_sent else "❌ No (User has DMs disabled)", inline=True)
        embed.set_footer(text=f"Timeout removed by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the untimeout
        await log_action(
            title="Timeout Removed",
            description=f"Timeout was removed from {user.mention} by {interaction.user.mention}\n**Reason:** {reason}\n**DM Sent:** {dm_sent}",
            color=discord.Color.green(),
            member=user
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error removing timeout: {str(e)}", ephemeral=True)

@bot.tree.command(name="purge", description="Delete multiple messages at once")
@has_leadership_role()
@app_commands.describe(
    amount="Number of messages to delete (1-100)",
    user="Only delete messages from this user (optional)"
)
async def purge_messages(interaction: discord.Interaction, amount: int, user: discord.Member = None):
    """Delete multiple messages from a channel"""
    try:
        # Validate amount
        if amount < 1 or amount > 100:
            await interaction.response.send_message("❌ Amount must be between 1 and 100!", ephemeral=True)
            return
        
        # Check permissions
        if not interaction.channel.permissions_for(interaction.guild.me).manage_messages:
            await interaction.response.send_message("❌ I don't have permission to manage messages in this channel!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Define check for user-specific purge
        def check(message):
            return user is None or message.author == user
        
        # Delete messages
        deleted = await interaction.channel.purge(limit=amount, check=check)
        
        embed = discord.Embed(
            title="🗑️ Messages Purged",
            description=f"**Deleted:** {len(deleted)} messages\n**Channel:** {interaction.channel.mention}",
            color=discord.Color.dark_grey(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        
        if user:
            embed.add_field(name="Filtered By", value=user.mention, inline=True)
        
        embed.set_footer(text=f"Purged by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.followup.send(embed=embed)
        
        # Log the purge
        log_embed = discord.Embed(
            title="Messages Purged",
            description=f"**Deleted:** {len(deleted)} messages\n**Channel:** {interaction.channel.mention}\n**By:** {interaction.user.mention}",
            color=discord.Color.dark_grey(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        if user:
            log_embed.add_field(name="Filtered By", value=user.mention, inline=True)
        
        await send_log(log_embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error purging messages: {str(e)}", ephemeral=True)

@bot.tree.command(name="slowmode", description="Set slowmode for the channel")
@has_leadership_role()
@app_commands.describe(
    seconds="Slowmode duration in seconds (0 to disable)",
    reason="Reason for setting slowmode"
)
async def set_slowmode(interaction: discord.Interaction, seconds: int, reason: str = "No reason provided"):
    """Set slowmode for the current channel"""
    try:
        # Validate seconds
        if seconds < 0 or seconds > 21600:  # 6 hours max
            await interaction.response.send_message("❌ Slowmode must be between 0 and 21600 seconds (6 hours)!", ephemeral=True)
            return
        
        # Set slowmode
        await interaction.channel.edit(slowmode_delay=seconds, reason=f"{reason} | Set by {interaction.user}")
        
        if seconds == 0:
            embed = discord.Embed(
                title="🐢 Slowmode Disabled",
                description=f"**Channel:** {interaction.channel.mention}\n**Reason:** {reason}",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
        else:
            embed = discord.Embed(
                title="🐢 Slowmode Set",
                description=f"**Channel:** {interaction.channel.mention}\n**Duration:** {seconds} seconds\n**Reason:** {reason}",
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
        
        embed.set_footer(text=f"Set by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the slowmode change
        await log_action(
            title="Slowmode Changed",
            description=f"Slowmode set to {seconds} seconds in {interaction.channel.mention} by {interaction.user.mention}\n**Reason:** {reason}",
            color=discord.Color.blue()
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error setting slowmode: {str(e)}", ephemeral=True)

@bot.tree.command(name="lock", description="Lock the current channel")
@has_leadership_role()
@app_commands.describe(reason="Reason for locking the channel")
async def lock_channel(interaction: discord.Interaction, reason: str = "No reason provided"):
    """Lock the current channel"""
    try:
        # Set permissions for @everyone
        await interaction.channel.set_permissions(
            interaction.guild.default_role,
            send_messages=False,
            reason=f"{reason} | Locked by {interaction.user}"
        )
        
        embed = discord.Embed(
            title="🔒 Channel Locked",
            description=f"**Channel:** {interaction.channel.mention}\n**Reason:** {reason}",
            color=discord.Color.red(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Locked by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the lock
        await log_action(
            title="Channel Locked",
            description=f"{interaction.channel.mention} was locked by {interaction.user.mention}\n**Reason:** {reason}",
            color=discord.Color.red()
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error locking channel: {str(e)}", ephemeral=True)

@bot.tree.command(name="unlock", description="Unlock the current channel")
@has_leadership_role()
@app_commands.describe(reason="Reason for unlocking the channel")
async def unlock_channel(interaction: discord.Interaction, reason: str = "No reason provided"):
    """Unlock the current channel"""
    try:
        # Reset permissions for @everyone
        await interaction.channel.set_permissions(
            interaction.guild.default_role,
            send_messages=None,  # Reset to default
            reason=f"{reason} | Unlocked by {interaction.user}"
        )
        
        embed = discord.Embed(
            title="🔓 Channel Unlocked",
            description=f"**Channel:** {interaction.channel.mention}\n**Reason:** {reason}",
            color=discord.Color.green(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        embed.set_footer(text=f"Unlocked by {interaction.user}", icon_url=interaction.user.avatar.url)
        
        await interaction.response.send_message(embed=embed)
        
        # Log the unlock
        await log_action(
            title="Channel Unlocked",
            description=f"{interaction.channel.mention} was unlocked by {interaction.user.mention}\n**Reason:** {reason}",
            color=discord.Color.green()
        )
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error unlocking channel: {str(e)}", ephemeral=True)


# ===============================
# MEMBER MANAGEMENT COMMANDS
# ===============================

@bot.tree.command(name="members", description="List all members with the member role")
async def list_members(interaction: discord.Interaction):
    """List all members who have the member role (1430527525263638619)"""
    try:
        member_role = interaction.guild.get_role(MEMBER_ROLE_ID)
        if not member_role:
            await interaction.response.send_message("❌ Member role not found!", ephemeral=True)
            return
        
        # Get all members with the role
        members_with_role = [member for member in interaction.guild.members if member_role in member.roles]
        
        if not members_with_role:
            embed = discord.Embed(
                title="👥 Members List",
                description="No members found with the member role.",
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            await interaction.response.send_message(embed=embed)
            return
        
        # Sort members alphabetically
        members_with_role.sort(key=lambda x: x.display_name.lower())
        
        # Create embed
        embed = discord.Embed(
            title="👥 Members List",
            description=f"All members with {member_role.mention} role",
            color=discord.Color.green(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        
        # Add member list (split into chunks if too long)
        member_list = []
        for member in members_with_role:
            member_list.append(f"{member.mention} ({member.display_name})")
        
        # Split into chunks of 20 to avoid field value limits
        chunk_size = 20
        for i in range(0, len(member_list), chunk_size):
            chunk = member_list[i:i + chunk_size]
            field_name = f"Members ({i+1}-{min(i+chunk_size, len(member_list))})"
            embed.add_field(
                name=field_name,
                value="\n".join(chunk) if chunk else "No members",
                inline=False
            )
        
        embed.set_footer(text=f"Total Members: {len(members_with_role)}")
        
        await interaction.response.send_message(embed=embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error listing members: {str(e)}", ephemeral=True)

@bot.tree.command(name="leadership", description="List all members with the leadership role")
async def list_leadership(interaction: discord.Interaction):
    """List all members who have the leadership role (1430530223530704967)"""
    try:
        leadership_role = interaction.guild.get_role(LEADERSHIP_ROLE_ID)
        if not leadership_role:
            await interaction.response.send_message("❌ Leadership role not found!", ephemeral=True)
            return
        
        # Get all members with the role
        members_with_role = [member for member in interaction.guild.members if leadership_role in member.roles]
        
        if not members_with_role:
            embed = discord.Embed(
                title="👑 Leadership Team",
                description="No members found with the leadership role.",
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            await interaction.response.send_message(embed=embed)
            return
        
        # Sort members alphabetically
        members_with_role.sort(key=lambda x: x.display_name.lower())
        
        # Create embed
        embed = discord.Embed(
            title="👑 Leadership Team",
            description=f"All members with {leadership_role.mention} role",
            color=discord.Color.gold(),
            timestamp=datetime.datetime.now(datetime.UTC)
        )
        
        # Add member list
        member_list = []
        for member in members_with_role:
            member_list.append(f"{member.mention} ({member.display_name})")
        
        # Split into chunks of 20 to avoid field value limits
        chunk_size = 20
        for i in range(0, len(member_list), chunk_size):
            chunk = member_list[i:i + chunk_size]
            field_name = f"Leadership ({i+1}-{min(i+chunk_size, len(member_list))})"
            embed.add_field(
                name=field_name,
                value="\n".join(chunk) if chunk else "No members",
                inline=False
            )
        
        embed.set_footer(text=f"Total Leadership Members: {len(members_with_role)}")
        
        await interaction.response.send_message(embed=embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error listing leadership: {str(e)}", ephemeral=True)

@bot.tree.command(name="member", description="Add a member and assign roles")
@has_support_role()
@app_commands.describe(user="The user to add roles to")
async def member_add(interaction: discord.Interaction, user: discord.Member):
    try:
        # Add roles to the user
        roles_to_add = []
        for role_id in MEMBER_ROLES:
            role = interaction.guild.get_role(role_id)
            if role:
                roles_to_add.append(role)
        
        if roles_to_add:
            await user.add_roles(*roles_to_add)
            
            # Send DM notification to user
            try:
                dm_embed = discord.Embed(
                    title="🎉 Welcome to the Member Team!",
                    description=f"You have been added as a member in **{interaction.guild.name}**",
                    color=discord.Color.green(),
                    timestamp=datetime.datetime.now(datetime.UTC)
                )
                dm_embed.add_field(name="Roles Added", value="\n".join([role.name for role in roles_to_add]), inline=False)
                dm_embed.add_field(name="Added By", value=interaction.user.mention, inline=True)
                dm_embed.set_footer(text="Welcome aboard!")
                
                await user.send(embed=dm_embed)
                dm_sent = True
            except:
                dm_sent = False
            
            embed = discord.Embed(
                title="Member Roles Added",
                description=f"Successfully added roles to {user.mention}",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now(datetime.UTC)
            )
            embed.add_field(name="Roles Added", value="\n".join([role.mention for role in roles_to_add]))
            embed.add_field(name="DM Sent", value="✅ Yes" if dm_sent else "❌ No (User has DMs disabled)", inline=True)
            embed.set_footer(text=f"Added by {interaction.user}", icon_url=interaction.user.avatar.url)
            
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("No valid roles found to add.", ephemeral=True)
            
    except Exception as e:
        await interaction.response.send_message(f"Error adding roles: {str(e)}", ephemeral=True)

# ===============================
# TICKET COMMANDS
# ===============================

@bot.tree.command(name="setup_tickets", description="Setup the ticket system")
@has_support_role()
async def setup_tickets(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Support Tickets",
        description="Click the button below to create a support ticket",
        color=discord.Color.blue()
    )
    view = TicketView()
    await interaction.channel.send(embed=embed, view=view)
    await interaction.response.send_message("Ticket system setup complete!", ephemeral=True)

@bot.tree.command(name="close", description="Close the current ticket")
async def close_ticket_command(interaction: discord.Interaction):
    if "ticket" in interaction.channel.name or "claimed" in interaction.channel.name:
        # Create a temporary view to handle the close
        view = TicketManagementView()
        await view.close_ticket(interaction, None)
    else:
        await interaction.response.send_message("This command can only be used in ticket channels.", ephemeral=True)

# ===============================
# UTILITY FUNCTIONS
# ===============================

async def log_action(title, description, color, member=None):
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.datetime.now(datetime.UTC)
    )
    
    if member:
        embed.set_thumbnail(url=member.avatar.url if member.avatar else member.default_avatar.url)
        embed.add_field(name="User ID", value=member.id, inline=True)
    
    await send_log(embed)

async def send_log(embed):
    log_channel = bot.get_channel(LOG_CHANNEL_ID)
    if log_channel:
        try:
            await log_channel.send(embed=embed)
        except Exception as e:
            print(f"❌ Error sending log: {e}")

@bot.event
async def on_ready():
    print(f'✅ {bot.user} has logged in!')
    try:
        synced = await bot.tree.sync()
        print(f"✅ Synced {len(synced)} command(s)")
    except Exception as e:
        print(f"❌ Error syncing commands: {e}")
    
    # Add persistent views
    bot.add_view(TicketView())
    bot.add_view(TicketManagementView())
    print("✅ Persistent views added")

# Run the bot
if __name__ == "__main__":
    # Replace 'YOUR_BOT_TOKEN' with your actual bot token
    bot.run('MTQzNjU5NTM1MTcyMDE2NTUwMg.G3B3wt.oI3R9X2J4vgnuYgNrAmdbydS3YyLGnpyuXXdVc')