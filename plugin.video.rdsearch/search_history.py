"""Local recent queries. Repeating a search always uses the current library."""
import json

LIMIT = 20


def recent(addon, profile):
    try:
        values = json.loads(addon.getSetting('search_' + profile) or '[]')
    except (ValueError, TypeError):
        return []
    if not isinstance(values, list):
        return []
    return [v for v in values if isinstance(v, str) and v.strip()][:LIMIT]


def save(addon, profile, values):
    addon.setSetting('search_' + profile, json.dumps(values[:LIMIT]) if values else '')


def remember(addon, profile, query):
    query = query.strip()
    if query:
        others = [v for v in recent(addon, profile) if v.casefold() != query.casefold()]
        save(addon, profile, [query] + others)


def prompt(addon, profile, dialog, menu, heading):
    """None cancels. An empty string is a valid all-files query."""
    values = recent(addon, profile)
    if not values:
        return dialog.input(heading).strip()
    caption = profile.capitalize() + ' · Recent searches'
    while values:
        choice = menu.select(caption, ['New search'] + values + ['Delete a search', 'Clear search history'])
        if choice < 0:
            return None
        if choice == 0:
            return dialog.input(heading).strip()
        if choice <= len(values):
            return values[choice - 1]
        if choice == len(values) + 1:
            index = menu.select('Delete a search', values)
            if index >= 0:
                values.pop(index)
                save(addon, profile, values)
        elif dialog.yesno(caption, 'Delete all recent searches for this profile?'):
            save(addon, profile, [])
            return None
    return None
