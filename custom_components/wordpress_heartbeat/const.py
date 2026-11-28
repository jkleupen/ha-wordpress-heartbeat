"""Constants for WordPress Site Heartbeat."""

DOMAIN = "wordpress_heartbeat"
TITLE = "WordPress Site Heartbeat"

CONF_WEBHOOK_ID = "webhook_id"
CONF_OFFLINE_HOURS = "offline_hours"
CONF_SITES = "sites"

DEFAULT_OFFLINE_HOURS = 36
# After a start or reload, wait this long before declaring anything offline.
STARTUP_GRACE_MINUTES = 20
MAX_PENDING = 20

SERVICE_REPORT = "report"

EVENT_OFFLINE = f"{DOMAIN}_offline"
EVENT_ONLINE = f"{DOMAIN}_online"
EVENT_UPDATES = f"{DOMAIN}_updates"
EVENT_PHP = f"{DOMAIN}_php"
EVENT_NEW_SITE = f"{DOMAIN}_new_site"

PHP_ALERT_STATUSES = ("patch_available", "outdated", "insecure")
PHP_BAD_STATUSES = ("outdated", "insecure")
