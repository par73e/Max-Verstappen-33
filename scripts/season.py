"""Single source of truth for Max Verstappen's 2015–2026 race data, season state, and DOM bindings.

Shared by scripts/build.py (via apply_home_season), scripts/build_pages.py, and scripts/check_pages.py.
"""
import json
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]

HISTORICAL_STANDINGS = {
    2025: 2, 2024: 1, 2023: 1, 2022: 1, 2021: 1,
    2020: 3, 2019: 3, 2018: 4, 2017: 6, 2016: 5, 2015: 12,
}


def ordinal(n):
    n_int = int(n)
    return str(n_int) + ('th' if 10 < n_int % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n_int % 10, 'th'))


def _set_text(el, value):
    if el is not None:
        el.clear()
        el.append(str(value))


def load_results(year, root=ROOT):
    path = Path(root) / f'content/results-{year}.json'
    if not path.exists():
        return []
    return json.loads(path.read_text())['MRData']['RaceTable']['Races']


def load_qualifying(year=2026, root=ROOT):
    path = Path(root) / f'content/qualifying-{year}.json'
    if not path.exists():
        return {}
    races = json.loads(path.read_text())['MRData']['RaceTable']['Races']
    return {r['round']: r['QualifyingResults'][0] for r in races if r.get('QualifyingResults')}


def load_standing(year=2026, root=ROOT):
    path = Path(root) / f'content/standings-{year}.json'
    data = json.loads(path.read_text())['MRData']['StandingsTable']['StandingsLists'][0]
    entry = data['DriverStandings'][0]
    return {
        'season': int(data['season']),
        'round': int(data['round']),
        'position': int(entry['position']),
        'positionText': str(entry['position']),
        'ordinal': ordinal(entry['position']),
        'points': str(entry['points']),
        'wins': int(entry['wins']),
    }


def load_hover_photo_rounds(root=ROOT):
    manifest = Path(root) / 'assets/source/calendar-2026/manifest.json'
    if not manifest.exists():
        return set()
    return {int(item['round']) for item in json.loads(manifest.read_text())}


def load_season_state(root=ROOT):
    root = Path(root)
    bio = json.loads((root / 'content/max.json').read_text())
    meta = bio.get('season2026') or {}
    year = int(meta.get('year', 2026))
    r_cur = load_results(year, root)
    standing = load_standing(year, root)

    all_results = [r for y in range(2015, year + 1) for r in load_results(y, root)]
    podiums = sum(int(r['Results'][0]['position']) <= 3 for r in all_results)
    wins = sum(r['Results'][0]['position'] == '1' for r in all_results)
    poles = sum(r['Results'][0].get('grid') == '1' for r in all_results)
    fls = sum(r['Results'][0].get('FastestLap', {}).get('rank') == '1' for r in all_results)
    titles = len(bio.get('driver', {}).get('championshipYears') or [2021, 2022, 2023, 2024])
    season_podiums = sum(int(r['Results'][0]['position']) <= 3 for r in r_cur)

    next_race = meta.get('nextRace')
    is_completed = meta.get('status') == 'completed' or next_race is None
    finale = meta.get('finale') or {}
    latest = r_cur[-1] if r_cur else None
    latest_pos = latest['Results'][0]['position'] if latest else ''
    prev_race = r_cur[-2] if len(r_cur) >= 2 else latest
    prev_pos = prev_race['Results'][0]['position'] if prev_race else ''
    circuit_to_track = {'losail': 'lusail', 'yas_marina': 'yas-marina', 'vegas': 'las-vegas'}
    prev_cid = (prev_race.get('Circuit', {}).get('circuitId', '') if prev_race else '').lower()
    prev_country = prev_race.get('Circuit', {}).get('Location', {}).get('country', '') if prev_race else ''
    prev_name = {'UAE': 'Abu Dhabi', 'USA': 'Las Vegas' if 'Las Vegas' in (prev_race or {}).get('raceName', '') else 'USA'}.get(prev_country, prev_country)

    focus = finale if is_completed else next_race
    sessions = focus.get('sessions') or {}
    tv_defaults = {
        'date-from-to-num': focus.get('dateRange', ''),
        'date-from-to-month': focus.get('month', ''),
        'circuit-lap-length': focus.get('lapLength', ''),
        'first-competed-date': focus.get('firstCompeted', ''),
        'circuit-distance': focus.get('distance', ''),
        'circuit-lap-amount': focus.get('laps', ''),
        'circuit-name': focus.get('circuit', ''),
        **sessions,
    }

    standings_by_year = dict(HISTORICAL_STANDINGS)
    standings_by_year[year] = standing['position']

    recap_slots = [
        (standing['ordinal'].upper(), 'CHAMPIONSHIP · 总榜'),
        (str(standing['points']), 'POINTS · 积分'),
        (str(standing['wins']), 'VICTORIES · 胜场'),
        (str(season_podiums), 'PODIUMS · 领奖台'),
    ]

    return {
        'year': year,
        'verified_on': meta.get('verifiedOn') or bio.get('verifiedOn', ''),
        'status': 'completed' if is_completed else 'active',
        'is_completed': is_completed,
        'total_rounds': int(meta.get('totalRounds', len(r_cur))),
        'next_race': next_race,
        'finale': finale,
        'focus': focus,
        'standing': {**standing, 'podiums': season_podiums},
        'standings_by_year': standings_by_year,
        'completed_rounds': {str(r['round']) for r in r_cur},
        'latest_race': {
            'round': int(latest['round']) if latest else standing['round'],
            'name': finale.get('name', latest['raceName']) if (is_completed and finale) else (latest['raceName'] if latest else ''),
            'track': finale.get('track', '') if (is_completed and finale) else '',
            'position': latest_pos,
            'ordinal': ordinal(latest_pos) if latest_pos else '',
            'date': latest['date'] if latest else '',
        },
        'previous_race': {
            'round': int(prev_race['round']) if prev_race else 0,
            'name': prev_name or (prev_race['raceName'] if prev_race else ''),
            'track': circuit_to_track.get(prev_cid, prev_cid),
            'position': prev_pos,
            'ordinal': ordinal(prev_pos) if prev_pos else '',
            'date': prev_race['date'] if prev_race else '',
        },
        'career': {
            'races': len(all_results),
            'podiums': podiums,
            'wins': wins,
            'poles': poles,
            'titles': titles,
            'fastest_laps': fls,
            'digits': [wins, poles, titles, fls],
        },
        'recap_slots': recap_slots,
        'tv_defaults': tv_defaults,
        'hover_photo_rounds': load_hover_photo_rounds(root),
        'on_track_desc': (
            f"Max Verstappen Formula 1 career statistics (2015–{year}): "
            f"{titles} World Titles, {wins} Wins, {podiums} Podiums, {poles} Pole Positions, "
            f"and {year} season highlights."
        ),
        'calendar_desc': (
            f"{year} Formula 1 race calendar, circuit visualiser, complete {year} season results "
            f"(P{standing['position']} · {standing['points']} pts), and Max Verstappen’s 2015–{year} race archive."
            if is_completed else
            f"{year} Formula 1 race calendar, circuit visualiser, next race countdown, and Max Verstappen’s 2015–{year} race archive."
        ),
        'highlights_caption': (
            f"A selection of Max’s most recent Formula 1 victories. Career totals and season results cover "
            f"2015–{year} (full {year} season, {len(r_cur)} rounds; P{standing['position']} · {standing['points']} pts)."
            if is_completed else
            f"A selection of Max’s most recent Formula 1 victories. Career totals and season results cover "
            f"2015–{year} (through Round {standing['round']})."
        ),
    }


def apply_home_season(soup, state=None, root=ROOT):
    """Sync Homepage Hero race card to the single-source season state (2026 Season Finale recap when completed)."""
    state = state or load_season_state(root)
    box = soup.select_one('.home-hero-next-race-w')
    if not box:
        return state
    focus = state['focus']
    track = focus.get('track', 'yas-marina')
    name = focus.get('name', 'Abu Dhabi')
    box['data-season-status'] = state['status']
    top_label = box.select_one('.home-hero-next-race-top .text-eyebrow')
    if top_label:
        _set_text(top_label, f"{state['year']} Finale" if state['is_completed'] else 'Next Race')
    for c in box.select('canvas[data-rive-input-track]'):
        c['data-rive-input-track'] = track
    row = box.select_one('.home-hero-next-race-row.is-1')
    if row:
        labels = row.select('.eyebrow-w .text-eyebrow')
        if len(labels) >= 1:
            _set_text(labels[0], name)
        if len(labels) >= 2:
            if state['is_completed']:
                _set_text(labels[1], f"gp · {state['latest_race']['ordinal']}")
            else:
                _set_text(labels[1], 'gp')
    return state


def apply_track_visualiser_defaults(view, state=None, root=ROOT, country_flags=None):
    """Sync static Track Visualiser fallback card so first paint matches the runtime default round."""
    state = state or load_season_state(root)
    tv = view.select_one('[data-cal-track-wrap]')
    if not tv:
        return state
    for key, val in state['tv_defaults'].items():
        if val:
            for el in tv.select(f'[data-cal-target="{key}"]'):
                _set_text(el, val)
    if country_flags:
        country = state['focus'].get('country', 'UAE')
        flag_src = country_flags.get(country)
        if flag_src:
            for img in tv.select('img[data-cal-target="circuit-flag"], [data-cal-target="circuit-flag"] img'):
                img['src'] = flag_src
                img['alt'] = state['focus'].get('name', country)
    summary = state['focus'].get('summary')
    if summary:
        for el in tv.select('.calendar-rich-text'):
            _set_text(el, summary)
    return state


def apply_countdown_or_recap(view, state=None, root=ROOT):
    """Replace expired countdowns with a self-contained, readable season recap card (zero countdown CSS/anim residue)."""
    state = state or load_season_state(root)
    focus = state['focus']
    track = focus.get('track', 'yas-marina')
    for cw in view.select('[data-countdown-wrap]'):
        cw['data-nav-theme-target'] = 'light'
        if state['is_completed']:
            cw['data-season-recap'] = str(state['year'])
            cw['style'] = 'position:relative;z-index:5;padding:clamp(3.5rem,7vw,6rem) 0;'
            cards_html = ''.join(
                f'<div class="mv-recap-card" style="background:rgba(255,255,255,.04);border:1px solid rgba(244,246,250,.12);'
                f'border-radius:12px;padding:clamp(1rem,2vw,1.5rem) clamp(.85rem,1.6vw,1.25rem);text-align:center;">'
                f'<div class="mv-recap-value" style="font-family:Mona,system-ui,sans-serif;font-weight:800;'
                f'font-size:clamp(2.2rem,4.6vw,4rem);line-height:1.05;letter-spacing:-.04em;color:#f4f6fa;">{val}</div>'
                f'<div class="mv-recap-label" style="margin-top:.5rem;font-size:clamp(.68rem,.85vw,.8rem);font-weight:700;'
                f'letter-spacing:.09em;text-transform:uppercase;color:#a6b6cb;">{label}</div>'
                f'</div>'
                for val, label in state['recap_slots']
            )
            recap_markup = (
                f'<div class="mv-season-recap-shell" style="position:relative;z-index:5;max-width:min(1040px,92vw);'
                f'margin:0 auto;padding:clamp(1.75rem,3.5vw,2.75rem) clamp(1.25rem,3vw,2.5rem);'
                f'background:rgba(16,27,48,.94);border:1px solid rgba(244,246,250,.16);border-radius:16px;'
                f'box-shadow:0 24px 60px rgba(6,11,22,.45);box-sizing:border-box;">'
                f'<div class="mv-recap-head" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;'
                f'gap:1rem;margin-bottom:clamp(1.25rem,2.5vw,2rem);padding-bottom:1rem;border-bottom:1px solid rgba(244,246,250,.12);">'
                f'<div style="display:flex;align-items:center;gap:.9rem;">'
                f'<div style="width:44px;height:32px;flex:0 0 auto;">'
                f'<canvas data-rive-artboard="circuits" data-rive-file="circuits" data-rive-fit="contain" '
                f'data-rive-input-color="color_lime" data-rive-input-track="{track}" data-rive-object="" '
                f'data-rive-state-machine="circuits" style="width:100%;height:100%;display:block;"></canvas>'
                f'</div>'
                f'<div>'
                f'<div style="font-size:clamp(.72rem,.9vw,.82rem);font-weight:750;letter-spacing:.12em;'
                f'text-transform:uppercase;color:#ef6b19;">{state["year"]} SEASON RECAP · {focus.get("name", "Abu Dhabi").upper()} WINNER</div>'
                f'<div style="margin-top:.2rem;font-size:clamp(.82rem,1vw,.92rem);color:#d8e1ed;">'
                f'2026 赛季收官战阿布扎比夺冠 · 全年 {state["total_rounds"]} 站总榜亚军</div>'
                f'</div></div>'
                f'<div style="font-size:.75rem;font-weight:650;letter-spacing:.08em;text-transform:uppercase;color:#a6b6cb;">'
                f'VERIFIED {state["verified_on"]}</div>'
                f'</div>'
                f'<div class="mv-recap-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));'
                f'gap:clamp(.75rem,1.8vw,1.25rem);">{cards_html}</div>'
                f'</div>'
            )
            cw.clear()
            cw.append(BeautifulSoup(recap_markup, 'html.parser'))
        else:
            for c in cw.select('canvas[data-rive-input-track]'):
                c['data-rive-input-track'] = track
            dt_str = focus.get('countdownTarget', '')
            if dt_str:
                for target in cw.select('[data-countdown-date-target]'):
                    _set_text(target, dt_str)
    return state


def apply_on_track_season(view, country_flags, state=None, root=ROOT):
    """Sync On Track hero previous/finale cards, standings header, and upcoming schedule list."""
    state = state or load_season_state(root)
    prev_race = state['previous_race'] if state['is_completed'] else state['latest_race']
    focus = state['focus']
    standing = state['standing']

    prev_sec = view.select_one('.on-t-hero-stats-ui-sec')
    if prev_sec:
        for c in prev_sec.select('canvas[data-rive-input-track]'):
            c['data-rive-input-track'] = prev_race['track'] or 'lusail'
        for node in list(prev_sec.find_all(string=True)):
            if str(node).strip() in ('Brazil', 'Las Vegas', 'Qatar', 'Abu Dhabi'):
                node.replace_with(prev_race['name'] or 'Qatar')
        for el in prev_sec.select('.on-t-hero-stats-ui-sec1-row.is-2 [data-text-format="position"]'):
            _set_text(el, prev_race['ordinal'])

    final_name = focus.get('name', 'Abu Dhabi')
    final_track = focus.get('track', 'yas-marina')
    final_dates = focus.get('dateRange', '04-06').replace('-', '–')
    final_month = focus.get('month', 'Dec')
    final_round = str(focus.get('round', state['total_rounds']))

    for box in view.select('.on-t-hero-stats-ui-box1-w, .on-t-hero-stats-ui-box2-w'):
        if state['is_completed']:
            box['data-season-status'] = 'completed'
        for node in list(box.find_all(string=True)):
            s = str(node).strip()
            if s == 'Next' and state['is_completed']:
                node.replace_with(f"{state['year']} Final")
            elif s in ('21', '22'):
                node.replace_with(final_round)
            elif s in ('Las Vegas', 'Qatar'):
                node.replace_with(final_name)
            elif s in ('19-21', '27-29'):
                node.replace_with(final_dates)
            elif s == 'Nov' and final_month:
                node.replace_with(final_month)
        country = focus.get('country', 'UAE')
        flag_src = country_flags.get(country)
        if flag_src:
            for img in box.select('.flag-w img'):
                img['src'] = flag_src
                img['alt'] = final_name
        for c in box.select('canvas[data-rive-input-track]'):
            c['data-rive-input-track'] = final_track

    sched_hdr = view.select_one('.calendar-schedule-standings-w')
    if sched_hdr:
        nums = sched_hdr.select('.text-on-t-stat-label-major')
        if len(nums) >= 1:
            _set_text(nums[0], standing['positionText'])
            suffix = nums[0].find_parent(class_='f1-highlight-grid-item-text-layout')
            if suffix:
                for el in suffix.select('.text-on-t-stat-label-sm'):
                    _set_text(el, standing['ordinal'][len(standing['positionText']):])
        if len(nums) >= 2:
            _set_text(nums[1], str(standing['round']))

    # Keep On Track's calendar/track section transparent so shared WebGL [data-gl="tracks"] renders cleanly;
    # the scroll helmet (y9) hides its own renderPlane on leave via scripts/engine_patches/scenes.py.
    cal_sec = view.select_one('.s.is-on-t-calendar')
    if cal_sec:
        cal_sec['data-nav-theme-target'] = 'light'
        if state['is_completed']:
            for node in list(cal_sec.find_all(string=True)):
                s = str(node).strip()
                if s.lower() == 'upcoming':
                    node.replace_with('Completed')
                elif 'upcoming racing schedule' in s.lower():
                    node.replace_with(
                        f"Max’s completed {state['year']} Formula 1 season — {state['total_rounds']} rounds, "
                        f"{standing['wins']} wins, {standing['podiums']} podiums, {standing['ordinal']} overall."
                    )

    # Hide completed rounds from On Track's visual schedule list while keeping their [data-cal-item]
    # metadata in DOM so the Track Visualiser loads Yas Marina (not fallback Melbourne) and supports switching.
    for row in list(view.select('[data-cal-item].is-schedule')):
        rnd = row.select_one('[data-text-format="round"]')
        if rnd and rnd.get_text(strip=True) in state['completed_rounds']:
            row['class'] = [c for c in (row.get('class') or []) if c != 'is-schedule']
            row['style'] = 'display:none'
            row['aria-hidden'] = 'true'

    return state
