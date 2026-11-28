# WordPress Site Heartbeat

A Home Assistant integration that watches WordPress sites for pending updates, PHP support status and missed reports. Each site runs a small plugin that posts its status to a Home Assistant webhook. Home Assistant never logs in to the site.

## What you get

Each site is a device with:

| Entity | Meaning |
|---|---|
| Reporting | Off when no report has arrived for 36 hours (configurable) |
| Last report | Time of the last report |
| WordPress version / Latest WordPress | Installed and latest versions |
| PHP version / Latest PHP patch | Installed version and latest patch of that branch |
| PHP support | `ok`, `patch_available`, `outdated` or `insecure` |
| PHP problem | PHP support is anything other than `ok` |
| Pending updates / Update available | Core, plugin and theme updates (full lists in attributes) |

A **Problems** sensor counts sites that are not reporting or run outdated or insecure PHP. Its attributes list them, plus sites with a PHP patch or other updates available, a combined updates message and any domains waiting for approval.

If a site cannot look up a value (for example its PHP status), the previous value is kept.

## Events

Use these as automation triggers to send whatever notifications you like.

| Event | Data |
|---|---|
| `wordpress_heartbeat_offline` | `site_id`, `name`, `last_seen` |
| `wordpress_heartbeat_online` | `site_id`, `name`, `down_minutes` |
| `wordpress_heartbeat_updates` | `site_id`, `name`, `updates`, `message` (all sites, one per line) |
| `wordpress_heartbeat_php` | `site_id`, `name`, `status`, `php_version`, `php_latest` |
| `wordpress_heartbeat_new_site` | `domain` |

## Install

1. In the Marketplace (HACS), add this repository as a custom integration, download it and restart Home Assistant.
2. Go to **Settings > Devices & services > Add integration** and choose **WordPress Site Heartbeat**.
3. Open **Configure > Show the webhook URL**.

## Set up each site

1. Copy [`wordpress-plugin/ha-site-reporter`](wordpress-plugin/ha-site-reporter) to the site's `wp-content/plugins/` folder (or zip the folder and upload it under **Plugins > Add New > Upload Plugin**), then activate **HA Site Reporter**.
2. Under **Tools > HA Site Reporter**, enter the webhook URL, save, and choose **Send report now**.
3. In Home Assistant choose **Configure > Approve a new site**.

The plugin is the same on every site. A site identifies itself by its domain. If it moves to a new domain, approve the new one as another domain for the existing site.

## Moving from a webhook automation

To compare both setups first, add this action to your existing webhook automation so it forwards each report:

```yaml
action: wordpress_heartbeat.report
continue_on_error: true
data:
  payload: "{{ trigger.json }}"
```

If that automation has a condition that filters on the domain, new domains will not be forwarded.

When you are ready to switch, turn the old automation off, then enter its webhook ID under **Configure > Settings**. The sites keep using the same URL.

## Security

The webhook URL is the only secret. Anyone who has it can send false reports, so do not publish it. Unknown domains are never added without your approval.
