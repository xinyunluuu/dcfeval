"""Map historical Harbor task IDs to their current directory names."""

TASK_NAMES = {
    "q01-ms24": "q01-microsoft",
    "q02-ms24": "q02-microsoft",
    "q03-ms24": "q03-microsoft",
    "q04-ms24": "q04-microsoft",
    "q05-disney": "q05-disney",
    "q06-dis24": "q06-disney",
    "q07-dis24": "q07-disney",
    "q08-dis25": "q08-disney",
    "q09-int25": "q09-intel",
    "q10-int25": "q10-intel",
    "q11-int25": "q11-intel",
    "intel-altera-v2": "q12-intel",
}

LEGACY_TASK_NAMES = {current: historical for historical, current in TASK_NAMES.items()}
