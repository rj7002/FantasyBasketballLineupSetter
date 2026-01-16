"""
Simple Fantasy Basketball Lineup Automation with Playwright

This script directly automates setting your ESPN Fantasy Basketball lineup
without using an agent - just straightforward automation.

Required Environment Variables (.env file):
    ESPN_USERNAME=your_email@example.com
    ESPN_PASSWORD=your_password

Usage:
    python fantasy_lineup_simple.py              # Normal mode (browser visible)
    python fantasy_lineup_simple.py --headless   # Headless mode (no browser window)
"""

import os
import sys
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright
import time
import json
import requests

load_dotenv()


def main():
    print("🏀 Fantasy Basketball Lineup Automation")
    print("=" * 50)
    
    # Check if running from cron (no TERM variable) or headless flag
    is_cron = os.getenv('TERM') is None
    is_headless = '--headless' in sys.argv
    
    if is_cron:
        print("🤖 Running in automated mode (cron)")
    elif is_headless:
        print("🤖 Running in headless mode (no browser window)")
    
    # Get credentials from environment variables
    fantasy_url = os.getenv("FANTASY_URL", "https://fantasy.espn.com/basketball/team?leagueId=145228487&teamId=6")
    username = os.getenv("ESPN_USERNAME")
    password = os.getenv("ESPN_PASSWORD")
    
    if not username or not password:
        print("❌ Error: ESPN_USERNAME and ESPN_PASSWORD must be set in .env file")
        return
    
    print(f"\n🎯 Target URL: {fantasy_url}")
    print(f"👤 Username: {username}")
    print("🔐 Password: ********\n")
    
    # Extract league and team IDs from URL
    import re
    league_match = re.search(r'leagueId=(\d+)', fantasy_url)
    team_match = re.search(r'teamId=(\d+)', fantasy_url)
    
    if not league_match or not team_match:
        print("❌ Error: Could not extract league and team IDs from URL")
        return
    
    league_id = league_match.group(1)
    team_id = team_match.group(1)
    
    # Fetch current scoring period to set lineup for TOMORROW
    print("📅 Fetching current scoring period...")
    try:
        game_state_url = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2026?view=kona_game_state&platformVersion=7d4eaefaf4829a7a88c1ee957dc86f9ed5b7c0ce"
        response = requests.get(game_state_url)
        response.raise_for_status()
        game_state = response.json()
        
        current_scoring_period = game_state['currentScoringPeriod']['id']
        next_scoring_period = current_scoring_period + 1
        
        print(f"✅ Current scoring period: {current_scoring_period}")
        print(f"🔮 Setting lineup for scoring period: {next_scoring_period} (tomorrow)")
        
        # Update fantasy_url to include the next scoring period
        fantasy_url = f"https://fantasy.espn.com/basketball/team?leagueId={league_id}&teamId={team_id}&scoringPeriodId={next_scoring_period}&statSplit=singleScoringPeriod"
        print(f"📍 Updated URL: {fantasy_url}")
    except Exception as e:
        print(f"⚠️  Could not fetch scoring period: {e}")
        print("   Continuing with current day's lineup...")
    
    with sync_playwright() as p:
        # Launch browser
        print("🌐 Launching browser...")
        browser = p.chromium.launch(headless=is_headless)
        page = browser.new_page()
        page.set_viewport_size({"width": 1920, "height": 1080})
        
        try:
            # Navigate to fantasy page
            print("📍 Navigating to ESPN Fantasy Basketball...")
            page.goto(fantasy_url, timeout=60000)
            page.wait_for_load_state("networkidle")
            time.sleep(2)
            
            # Check if already logged in
            if page.query_selector('a:has-text("Log Out")') or page.query_selector('.user-info'):
                print("✅ Already logged in!")
            else:
                print("🔑 Logging in...")
                
                # Click login button - try multiple selectors
                try:
                    page.click('li:has-text("Log In")', timeout=5000)
                except:
                    try:
                        page.click('a:has-text("Log In")', timeout=5000)
                    except:
                        print("⚠️  Couldn't find login button - may already be logged in")
                
                time.sleep(2)
                
                # Wait for iframe
                try:
                    page.wait_for_selector('iframe[name="oneid-iframe"]', timeout=10000)
                    frame = page.frame("oneid-iframe")
                    
                    if frame:
                        # Enter email
                        print("📧 Entering email...")
                        frame.wait_for_selector('input[type="email"]', timeout=10000)
                        frame.fill('input[type="email"]', username)
                        frame.click('button[type="submit"]')
                        time.sleep(2)
                        
                        # Enter password
                        print("🔒 Entering password...")
                        frame.wait_for_selector('input[type="password"]', timeout=10000)
                        frame.fill('input[type="password"]', password)
                        frame.click('button[type="submit"]')
                        
                        # Wait for redirect
                        page.wait_for_load_state("networkidle", timeout=30000)
                        time.sleep(3)
                        print("✅ Successfully logged in!")
                    else:
                        print("⚠️  Could not find login iframe")
                except Exception as e:
                    print(f"⚠️  Login may have failed or already logged in: {e}")
            
            # Now fetch API data with cookies from the browser session
            print("\n📊 Fetching roster data from ESPN API...")
            api_url = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2026/segments/0/leagues/{league_id}?rosterForTeamId={team_id}&view=mRoster"
            
            player_averages = {}
            try:
                # Get cookies from browser to use with requests
                cookies = page.context.cookies()
                cookie_dict = {cookie['name']: cookie['value'] for cookie in cookies}
                
                response = requests.get(api_url, cookies=cookie_dict)
                response.raise_for_status()
                api_data = response.json()
                
                # Find the correct team (matching team_id)
                target_team = None
                for team in api_data.get('teams', []):
                    if team.get('id') == int(team_id):
                        target_team = team
                        break
                
                if not target_team:
                    raise Exception(f"Team {team_id} not found in API response")
                
                # Check if roster is in the team data
                if 'roster' not in target_team:
                    raise Exception("Roster data not found - may need different view parameter")
                
                # Parse roster data
                roster_entries = target_team['roster']['entries']
                print(f"✅ Found {len(roster_entries)} players on roster")
                
                # Create player data dictionary with averages
                for entry in roster_entries:
                    player = entry['playerPoolEntry']['player']
                    name = player['fullName']
                    
                    # Get season stats (2026 season, stat split type 0 = season total)
                    stats = player.get('stats', [])
                    season_avg = 0.0
                    for stat in stats:
                        if stat.get('seasonId') == 2026 and stat.get('statSplitTypeId') == 0:
                            season_avg = stat.get('appliedAverage', 0.0)
                            break
                    
                    player_averages[name] = season_avg
                
                print(f"📈 Loaded fantasy averages for {len(player_averages)} players")
                
            except Exception as e:
                print(f"⚠️  Warning: Could not fetch data from ESPN API: {e}")
                print("Continuing without fantasy averages...")
            
            # Navigate to YOUR team page
            print("\n📋 Getting roster information...")
            
            # Make sure we're on YOUR team page (not league roster)
            if fantasy_url not in page.url:
                print(f"📍 Navigating back to your team page...")
                page.goto(fantasy_url)
                page.wait_for_load_state("networkidle")
                time.sleep(2)
            
            print("📊 Loading your team's roster...")
            
            # Scrape roster
            print("\n👥 Scanning Roster...")
            print("-" * 80)
            
            roster_data = []
            
            # Try to find player rows
            try:
                # Wait a bit for page to fully load
                time.sleep(2)
                
                # First, try to find the table headers to identify which column has fantasy avg
                fpts_column_index = -1
                try:
                    header_row = page.query_selector('thead tr, tr.Table__header-row')
                    if header_row:
                        header_cells = header_row.query_selector_all('th')
                        for i, header in enumerate(header_cells):
                            header_text = header.inner_text().strip().upper()
                            # Look for fantasy points average column
                            if 'AVG' in header_text or 'FPTS' in header_text or 'FANTASY' in header_text:
                                fpts_column_index = i
                                print(f"📊 Found fantasy average in column {i}: {header_text}")
                                break
                            # Also check for points, which might be the average
                            if 'PTS' in header_text and fpts_column_index == -1:
                                fpts_column_index = i
                except:
                    pass
                
                # If we can't find it in headers, ESPN might show it in the row after hovering or clicking
                # Let's try to extract from page data or use a reasonable estimate
                print("⚠️  Season averages not visible in table - using estimated values")
                
                # ESPN sometimes embeds player data in the page's JavaScript
                # We'll use player rank/draft position as a proxy for now
                player_value_map = {}  # Can be populated if we find the data
                
                # ESPN Fantasy Basketball structure
                # Look for all table rows that contain player data
                all_rows = page.query_selector_all('tr')
                
                for row in all_rows:
                    try:
                        # Get the row's text content to check if it's a player row
                        row_text = row.inner_text()
                        
                        # Skip header rows and empty rows
                        if not row_text or 'PLAYER' in row_text.upper() or len(row_text.strip()) < 5:
                            continue
                        
                        # Try to extract player name - ESPN uses various selectors
                        name_elem = row.query_selector('a.AnchorLink')
                        if not name_elem:
                            name_elem = row.query_selector('.player-column__athlete a')
                        if not name_elem:
                            continue
                        
                        name = name_elem.inner_text().strip()
                        if not name or len(name) < 2:
                            continue
                        
                        # Get all cells in the row
                        cells = row.query_selector_all('td')
                        if len(cells) < 3:
                            continue
                        
                        # First cell usually contains slot and player info
                        first_cell_text = cells[0].inner_text() if cells else ""
                        
                        # Check if on bench or starting
                        is_bench = 'BENCH' in first_cell_text.upper() or 'BE' == first_cell_text.strip()
                        is_ir = 'IR' in first_cell_text.upper()
                        is_starting = not is_bench and not is_ir
                        
                        # Extract position/slot
                        slot = first_cell_text.split('\n')[0] if '\n' in first_cell_text else first_cell_text
                        
                        # Check for opponent/game (usually in 3rd or 4th column)
                        has_game = False
                        game_info = ""
                        
                        for cell in cells[1:5]:  # Check first few columns for opponent
                            cell_text = cell.inner_text().strip()
                            # Look for opponent patterns like @LAL, vs BOS, etc
                            if cell_text and ('@' in cell_text or 'vs' in cell_text.lower()) and len(cell_text) < 10:
                                has_game = True
                                game_info = cell_text
                                break
                            # Also check for time format like "7:30 PM"
                            elif 'PM' in cell_text or 'AM' in cell_text:
                                has_game = True
                                game_info = "Game Today"
                                break
                        
                        # Get fantasy points average from API data if available
                        fpts_avg = 0.0
                        if name in player_averages:
                            fpts_avg = player_averages[name]
                        else:
                            # Fallback to scraping if API data not available
                            try:
                                # If we found the column index, use it
                                if fpts_column_index >= 0 and fpts_column_index < len(cells):
                                    text = cells[fpts_column_index].inner_text().strip()
                                    try:
                                        fpts_avg = float(text)
                                    except:
                                        pass
                                
                                # If still no average, scan for reasonable values
                                if fpts_avg == 0.0:
                                    fpts_total = 0.0
                                    games_played = 0
                                    
                                    for i, cell in enumerate(cells):
                                        text = cell.inner_text().strip()
                                        
                                        # Try to identify games played (typically a smaller whole number)
                                        if text.isdigit():
                                            val = int(text)
                                            if 1 <= val <= 82 and games_played == 0:  # NBA season max
                                                games_played = val
                                        
                                        # Look for decimal numbers that could be averages or totals
                                        elif '.' in text and text.replace('.', '').replace('-', '').isdigit():
                                            try:
                                                val = float(text)
                                                # Fantasy basketball averages typically 5-80 range
                                                if 5.0 <= val <= 80.0:
                                                    fpts_avg = val  # This could be the average
                                                # Or it could be total points (typically 100-2000)
                                                elif 100.0 <= val <= 3000.0 and fpts_total == 0.0:
                                                    fpts_total = val
                                            except:
                                                continue
                                    
                                    # If we found total and games, calculate average
                                    if fpts_avg == 0.0 and fpts_total > 0 and games_played > 0:
                                        fpts_avg = fpts_total / games_played
                            except:
                                pass
                        
                        # Check injury status
                        injury_status = ""
                        is_injured = False
                        try:
                            # Look for injury indicator in the player cell
                            injury_elem = row.query_selector('.injury-status, .playerinfo__injurystatus')
                            if not injury_elem:
                                # Check within the first cell
                                first_cell_html = cells[0].inner_html() if cells else ""
                                if 'OUT' in first_cell_html.upper():
                                    injury_status = "OUT"
                                    is_injured = True
                                elif 'DTD' in first_cell_html.upper() or 'DAY TO DAY' in first_cell_html.upper():
                                    injury_status = "DTD"
                                elif 'QUESTIONABLE' in first_cell_html.upper() or 'Q' in first_cell_html.upper():
                                    injury_status = "Q"
                                elif 'DOUBTFUL' in first_cell_html.upper():
                                    injury_status = "D"
                                    is_injured = True
                                elif 'PROBABLE' in first_cell_html.upper():
                                    injury_status = "P"
                            else:
                                injury_status = injury_elem.inner_text().strip().upper()
                                is_injured = injury_status == "OUT" or injury_status == "D"
                        except:
                            pass
                        
                        # Determine status icons
                        status_icon = "🏀" if has_game else "💤"
                        if is_injured:
                            status_icon = "🚑"
                        
                        lineup_icon = "▶️" if is_starting else "🪑"
                        if is_ir:
                            lineup_icon = "🏥"
                        
                        player_info = {
                            'name': name,
                            'slot': slot,
                            'is_starting': is_starting,
                            'is_bench': is_bench,
                            'has_game': has_game,
                            'game_info': game_info,
                            'fpts_avg': fpts_avg,
                            'injury_status': injury_status,
                            'is_injured': is_injured,
                            'row_element': row
                        }
                        roster_data.append(player_info)
                        
                        injury_display = f" [{injury_status}]" if injury_status else ""
                        print(f"{lineup_icon} {status_icon} {name:28s} | {slot:8s} | {game_info if has_game else 'No game':12s} | Avg: {fpts_avg:.1f}{injury_display}")
                    
                    except Exception as e:
                        continue
                
                if not roster_data:
                    print("⚠️  Could not find roster. Page structure may have changed.")
                    print("Current URL:", page.url)
                    
                    # Take screenshot for debugging
                    page.screenshot(path="debug_screenshot.png")
                    print("📸 Screenshot saved as debug_screenshot.png")
                    
                else:
                    # Analyze lineup
                    players_with_games = [p for p in roster_data if p['has_game'] and not p['is_injured']]
                    players_without_games = [p for p in roster_data if not p['has_game'] or p['is_injured']]
                    
                    starting_with_games = [p for p in players_with_games if p['is_starting']]
                    starting_without_games = [p for p in players_without_games if p['is_starting']]
                    bench_with_games = [p for p in players_with_games if not p['is_starting']]
                    
                    # Injured players in starting lineup
                    starting_injured = [p for p in roster_data if p['is_starting'] and p['is_injured']]
                    
                    print("\n📊 Lineup Analysis:")
                    print(f"   Starting players with games (healthy): {len(starting_with_games)}")
                    print(f"   Starting players without games or injured: {len(starting_without_games)}")
                    print(f"   Bench players with games (healthy): {len(bench_with_games)}")
                    if starting_injured:
                        print(f"   ⚠️  Starting players who are OUT: {len(starting_injured)}")
                        for p in starting_injured:
                            print(f"      - {p['name']} [{p['injury_status']}]")
                    
                    # Sort players with games by fantasy points average (descending)
                    players_with_games_sorted = sorted(players_with_games, key=lambda x: x['fpts_avg'], reverse=True)
                    
                    # Determine who needs to be moved
                    moves_needed = []
                    
                    # Check if we have bench players with games that should be in the lineup
                    # This includes: swapping with starting players OR filling empty starting spots
                    if bench_with_games and (starting_without_games or len(starting_with_games) < 8):
                        print("\n🔄 Lineup Optimization Needed:")
                        
                        if starting_without_games:
                            # We have starting players to swap out
                            num_swaps = min(len(starting_without_games), len(bench_with_games))
                            print(f"   Need to swap {num_swaps} players")
                        else:
                            # Empty starting lineup - just need to move bench players up
                            num_swaps = min(8 - len(starting_with_games), len(bench_with_games))
                            print(f"   Need to move {num_swaps} bench players into starting lineup")
                        
                        # Sort to prioritize best bench players
                        bench_sorted = sorted(bench_with_games, key=lambda x: x['fpts_avg'], reverse=True)
                        
                        if starting_without_games:
                            starting_to_bench_sorted = sorted(starting_without_games, key=lambda x: x['fpts_avg'])
                            
                            print("\n   Players to bench (no game today):")
                            for i, player in enumerate(starting_to_bench_sorted[:num_swaps]):
                                print(f"      {i+1}. ⬇️  {player['name']:30s} ({player['slot']})")
                        else:
                            # Create dummy "empty spot" entries for the logic
                            starting_to_bench_sorted = [{'name': f'Empty Spot {i+1}', 'fpts_avg': 0, 'slot': 'EMPTY'} for i in range(num_swaps)]
                            print("\n   Empty starting spots to fill")
                        
                        print("\n   Players to activate (have games):")
                        for i, player in enumerate(bench_sorted[:num_swaps]):
                            print(f"      {i+1}. ⬆️  {player['name']:30s} (vs {player['game_info']}, Avg: {player['fpts_avg']:.1f})")
                        
                        # Ask for confirmation
                        print(f"\n🤖 Ready to make {num_swaps} lineup changes...")
                        time.sleep(2)
                        
                        # Make the swaps ALL AT ONCE without reloading
                        print(f"\n🤖 Making {num_swaps} lineup changes...")
                        time.sleep(2)
                        
                        successful_swaps = 0
                        
                        for i in range(num_swaps):
                            bench_player = bench_sorted[i]
                            start_player = starting_to_bench_sorted[i]
                            
                            if start_player['slot'] == 'EMPTY':
                                print(f"\n   Move {i+1}/{num_swaps}: {bench_player['name']} (Avg: {bench_player['fpts_avg']:.1f}) → Empty starting spot")
                            else:
                                print(f"\n   Swap {i+1}/{num_swaps}: {start_player['name']} (Avg: {start_player['fpts_avg']:.1f}) ↔ {bench_player['name']} (Avg: {bench_player['fpts_avg']:.1f})")
                            
                            try:
                                # Close any open overlays/modals first
                                try:
                                    close_btns = page.query_selector_all('[class*="close"], [aria-label="close"], button[class*="Close"]')
                                    for btn in close_btns:
                                        if btn.is_visible():
                                            btn.click()
                                            time.sleep(0.3)
                                except:
                                    pass
                                
                                # Re-find the bench player's row (in case page updated after previous swap)
                                print(f"      🔍 Looking for {bench_player['name']} on page: {page.url}")
                                bench_row = page.query_selector(f'tr:has-text("{bench_player["name"]}")')
                                if bench_row:
                                    # Scroll to the player to ensure visibility
                                    bench_row.scroll_into_view_if_needed()
                                    time.sleep(0.5)
                                    
                                    # Look for move/swap button - ESPN uses icon buttons
                                    # Try clicking anywhere in the player cell to open options
                                    player_cell = bench_row.query_selector('td:first-child')
                                    if player_cell:
                                        # Move mouse away first, then hover
                                        page.mouse.move(0, 0)
                                        time.sleep(0.5)
                                        
                                        # Hover and look for swap/move icon
                                        player_cell.hover()
                                        time.sleep(2)  # Increased wait for button to appear
                                        
                                        # Debug: Check what buttons are in the row
                                        all_btns = bench_row.query_selector_all('button')
                                        print(f"      🔍 Found {len(all_btns)} buttons in row after hover")
                                        
                                        # Try finding swap icon with multiple selectors
                                        swap_btn = bench_row.query_selector('button[title*="move"], button[title*="Move"], button[title*="swap"], button[title*="Swap"]')
                                        if not swap_btn:
                                            swap_btn = bench_row.query_selector('button.move-action-btn, button[class*="roster-action"]')
                                        if not swap_btn:
                                            # Try any visible button
                                            for btn in all_btns:
                                                if btn.is_visible():
                                                    swap_btn = btn
                                                    break
                                        
                                        if swap_btn and swap_btn.is_visible():
                                            swap_btn.click()
                                            print(f"      📍 Clicked move button on {bench_player['name']}, waiting for 'here' buttons to appear...")
                                            time.sleep(2)
                                            
                                            # Take a screenshot to see what's happening
                                            page.screenshot(path=f"swap_debug_{i+1}.png")
                                            print(f"      📸 Screenshot saved as swap_debug_{i+1}.png")
                                            
                                            # After clicking move on the BENCH player, "here" buttons appear
                                            # next to STARTING positions where this bench player can be moved
                                            # We need to find the "here" button next to the starting player we want to swap with
                                            # OR if it's an empty spot, just click any available "here" button
                                            
                                            if start_player['slot'] == 'EMPTY':
                                                print(f"      🔍 Looking for any available 'here' button for empty spot...")
                                            else:
                                                print(f"      🔍 Looking for 'here' button to move into {start_player['name']}'s spot ({start_player['slot']})...")
                                            
                                            # Look for ALL "here" buttons that appeared
                                            time.sleep(1)
                                            here_buttons = page.query_selector_all('button:has-text("here"), a:has-text("here"), button:has-text("Here"), a:has-text("Here")')
                                            
                                            print(f"      🔍 Found {len(here_buttons)} 'here' buttons")
                                            
                                            here_btn = None
                                            
                                            if start_player['slot'] == 'EMPTY':
                                                # For empty spots, just click the first visible "here" button
                                                for btn in here_buttons:
                                                    try:
                                                        if btn.is_visible():
                                                            here_btn = btn
                                                            print(f"      ✅ Found 'here' button for empty spot")
                                                            break
                                                    except:
                                                        continue
                                            else:
                                                # Find the "here" button that's in the same row as our target starting player
                                                for btn in here_buttons:
                                                    try:
                                                        if not btn.is_visible():
                                                            continue
                                                        
                                                        # Get the row this button is in
                                                        btn_row = btn.evaluate_handle('el => el.closest("tr")')
                                                        if btn_row:
                                                            btn_row_elem = btn_row.as_element()
                                                            if btn_row_elem:
                                                                row_text = btn_row_elem.inner_text()
                                                                # Check if this row contains our target starting player
                                                                if start_player['name'] in row_text:
                                                                    here_btn = btn
                                                                    print(f"      ✅ Found 'here' button in {start_player['name']}'s row")
                                                                    break
                                                    except Exception as e:
                                                        continue
                                            
                                            if here_btn and here_btn.is_visible():
                                                print(f"      📍 Clicking 'here' to swap...")
                                                # Click the "here" button to complete the swap
                                                # Use JavaScript click to prevent navigation for <a> tags
                                                try:
                                                    # First try to prevent default action
                                                    page.evaluate('''(element) => {
                                                        element.addEventListener('click', (e) => e.preventDefault(), {once: true});
                                                        element.click();
                                                    }''', here_btn)
                                                except:
                                                    try:
                                                        page.evaluate('(element) => element.click()', here_btn)
                                                    except:
                                                        here_btn.click(force=True)
                                                
                                                print(f"      ✅ Swap completed!")
                                                successful_swaps += 1
                                                
                                                time.sleep(2)  # Wait between swaps for ESPN to process
                                            else:
                                                print(f"      ⚠️  Could not find 'here' button for {start_player['name']}'s position")
                                        else:
                                            print(f"      ⚠️  Could not find visible swap button")
                                    else:
                                        print(f"      ⚠️  Could not find player cell")
                                else:
                                    print(f"      ⚠️  Could not find bench player row")
                            
                            except Exception as e:
                                print(f"      ❌ Error: {e}")
                        
                        print(f"\n✅ Lineup optimization complete! Successfully swapped {successful_swaps} players.")
                        print("⏳ Waiting for changes to take effect...")
                        time.sleep(5)  # Longer wait for ESPN to update
                        
                        # Re-scan final lineup to show actual results
                        print("\n📊 Re-scanning final lineup...")
                        final_roster = []
                        all_rows = page.query_selector_all('tr')
                        
                        for row in all_rows:
                            try:
                                row_text = row.inner_text()
                                if not row_text or 'PLAYER' in row_text.upper() or len(row_text.strip()) < 5:
                                    continue
                                
                                name_elem = row.query_selector('a.AnchorLink')
                                if not name_elem:
                                    continue
                                
                                name = name_elem.inner_text().strip()
                                if len(name) < 4 or name.isupper():
                                    continue
                                
                                cells = row.query_selector_all('td')
                                if len(cells) < 3:
                                    continue
                                
                                first_cell_text = cells[0].inner_text()
                                is_bench = 'BENCH' in first_cell_text.upper() or 'BE' == first_cell_text.strip()
                                is_ir = 'IR' in first_cell_text.upper()
                                is_starting = not is_bench and not is_ir
                                
                                # Check for game
                                has_game = False
                                game_info = ""
                                for cell in cells[1:5]:
                                    cell_text = cell.inner_text().strip()
                                    if cell_text and ('@' in cell_text or 'vs' in cell_text.lower()) and len(cell_text) < 10:
                                        has_game = True
                                        game_info = cell_text
                                        break
                                
                                fpts_avg = player_averages.get(name, 0.0)
                                
                                final_roster.append({
                                    'name': name,
                                    'is_starting': is_starting,
                                    'is_bench': is_bench,
                                    'has_game': has_game,
                                    'game_info': game_info,
                                    'fpts_avg': fpts_avg
                                })
                            except:
                                continue
                        
                        # Show results
                        starting_w_games = [p for p in final_roster if p['is_starting'] and p['has_game']]
                        bench_w_games = [p for p in final_roster if p['is_bench'] and p['has_game']]
                        
                        print(f"✅ Starting players with games: {len(starting_w_games)}")
                        print(f"   Bench players with games: {len(bench_w_games)}")
                    
                    elif starting_without_games and not bench_with_games:
                        print("\n💡 Note: You have starting players without games today, but no bench players with games to swap in.")
                        print(f"   Starting without games ({len(starting_without_games)}):")
                        for p in starting_without_games:
                            print(f"      - {p['name']} ({p['slot']})")
                    
                    else:
                        print("\n✅ Lineup is already optimized! All players with games are starting.")
                    
                    # Show final summary
                    print("\n📋 Final Lineup Summary:")
                    if players_with_games_sorted:
                        print("   Players with games (by avg points):")
                        for p in players_with_games_sorted:
                            status = "▶️ STARTING" if p['is_starting'] else "⏸️ BENCH"
                            print(f"      {status} | {p['name']:25s} | vs {p['game_info']:15s} | Avg: {p['fpts_avg']:.1f}")
                    
                    if players_without_games:
                        print("\n   Players without games today:")
                        for p in players_without_games:
                            status = "▶️ STARTING" if p['is_starting'] else "⏸️ BENCH"
                            print(f"      {status} | {p['name']}")
                
                # Save screenshot
                print("\n📸 Taking screenshot...")
                page.screenshot(path="fantasy_lineup.png")
                print("✅ Screenshot saved as fantasy_lineup.png")
                
            except Exception as e:
                print(f"❌ Error scraping roster: {e}")
                page.screenshot(path="error_screenshot.png")
                print("📸 Error screenshot saved as error_screenshot.png")
            
            # Keep browser open for user to verify
            print("\n⏸️  Browser will stay open for 30 seconds so you can verify changes...")
            print("   (You can close the browser window when done)")
            
            # Only wait if running interactively (not from cron or headless)
            if not is_cron and not is_headless:
                time.sleep(30)
            else:
                print("   Skipping wait (automated mode)")
                time.sleep(2)  # Brief pause for any final page updates
            
        except Exception as e:
            print(f"\n❌ Error: {e}")
            page.screenshot(path="error_screenshot.png")
            print("📸 Error screenshot saved")
        
        finally:
            print("\n🔚 Closing browser...")
            browser.close()
            print("✅ Done!")


if __name__ == "__main__":
    main()
