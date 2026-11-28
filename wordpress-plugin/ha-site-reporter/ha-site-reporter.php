<?php
/**
 * Plugin Name: HA Site Reporter
 * Description: Periodically posts the WordPress version, PHP version, PHP support status and pending core/plugin/theme updates to a Home Assistant webhook. Set the webhook URL and how often it reports under Tools > HA Site Reporter.
 * Version: 1.3.0
 * Author: Magnolia Tech
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

const HAR_DEFAULT_HOURS = 12;

/**
 * Allowed reporting frequencies, in hours => label.
 */
function har_interval_choices() {
	return array(
		1  => 'Every hour',
		3  => 'Every 3 hours',
		6  => 'Every 6 hours',
		12 => 'Every 12 hours (default)',
		24 => 'Every 24 hours',
	);
}

/**
 * The Home Assistant webhook URL saved under Tools > HA Site Reporter (empty if not set yet).
 */
function har_webhook_url() {
	return trim( (string) get_option( 'har_webhook_url', '' ) );
}

/**
 * The saved reporting frequency in hours (12 unless changed).
 */
function har_interval_hours() {
	$hours = (int) get_option( 'har_interval_hours', HAR_DEFAULT_HOURS );
	return array_key_exists( $hours, har_interval_choices() ) ? $hours : HAR_DEFAULT_HOURS;
}

/**
 * This site's domain name (e.g. example.com), taken from the WordPress site URL.
 * Home Assistant uses it to tell sites apart.
 */
function har_site_domain() {
	$host = wp_parse_url( home_url(), PHP_URL_HOST );
	$host = strtolower( (string) $host );
	return preg_replace( '/^www\./', '', $host );
}

// Register the schedule using the saved frequency.
add_filter( 'cron_schedules', function ( $schedules ) {
	$hours                 = har_interval_hours();
	$schedules['har_interval'] = array(
		'interval' => $hours * HOUR_IN_SECONDS,
		'display'  => 'Every ' . $hours . ' hour(s) (HA Site Reporter)',
	);
	return $schedules;
} );

/**
 * Make sure the report is scheduled with the saved frequency. Reschedules if the
 * frequency changed or the event uses an older schedule name.
 */
function har_ensure_scheduled( $force = false ) {
	$event = wp_get_scheduled_event( 'har_report' );
	if ( $event && ! $force && 'har_interval' === $event->schedule && (int) $event->interval === har_interval_hours() * HOUR_IN_SECONDS ) {
		return;
	}
	wp_clear_scheduled_hook( 'har_report' );
	wp_schedule_event( time() + 60, 'har_interval', 'har_report' );
}
register_activation_hook( __FILE__, function () {
	har_ensure_scheduled( true );
} );
register_deactivation_hook( __FILE__, function () {
	wp_clear_scheduled_hook( 'har_report' );
} );
add_action( 'init', 'har_ensure_scheduled' );
add_action( 'har_report', 'har_send_report' );

/**
 * Build the payload and post it to Home Assistant. Returns a short result string.
 */
function har_send_report() {
	$url = har_webhook_url();
	if ( '' === $url ) {
		$result = 'Not sent: no webhook URL set (Tools > HA Site Reporter)';
		update_option( 'har_last_result', gmdate( 'Y-m-d H:i:s' ) . ' UTC - ' . $result, false );
		return $result;
	}

	require_once ABSPATH . 'wp-admin/includes/plugin.php';
	require_once ABSPATH . 'wp-admin/includes/update.php';
	require_once ABSPATH . 'wp-includes/update.php';

	// Force fresh update data from wordpress.org.
	delete_site_transient( 'update_core' );
	delete_site_transient( 'update_plugins' );
	delete_site_transient( 'update_themes' );
	wp_version_check( array(), true );
	wp_update_plugins();
	wp_update_themes();

	// Core.
	$core_update = '';
	$wp_latest   = '';
	$core        = get_core_updates();
	if ( is_array( $core ) ) {
		foreach ( $core as $c ) {
			if ( '' === $wp_latest && isset( $c->current ) && version_compare( (string) $c->current, get_bloginfo( 'version' ), '>=' ) ) {
				$wp_latest = (string) $c->current;
			}
			if ( isset( $c->response ) && 'upgrade' === $c->response ) {
				$core_update = (string) $c->current;
				break;
			}
		}
	}

	// Plugins.
	$plugin_updates = array();
	$all_plugins    = get_plugins();
	$pt             = get_site_transient( 'update_plugins' );
	if ( $pt && ! empty( $pt->response ) ) {
		foreach ( $pt->response as $file => $data ) {
			$name             = isset( $all_plugins[ $file ]['Name'] ) ? $all_plugins[ $file ]['Name'] : dirname( $file );
			$plugin_updates[] = $name . ( isset( $data->new_version ) ? ' ' . $data->new_version : '' );
		}
	}

	// Themes.
	$theme_updates = array();
	$tt            = get_site_transient( 'update_themes' );
	if ( $tt && ! empty( $tt->response ) ) {
		foreach ( $tt->response as $slug => $data ) {
			$theme_updates[] = wp_get_theme( $slug )->get( 'Name' ) . ( isset( $data['new_version'] ) ? ' ' . $data['new_version'] : '' );
		}
	}

	// PHP support status, using the same wordpress.org service as Site Health.
	$php_version = PHP_VERSION;
	$php_status  = 'unknown';
	$resp        = wp_remote_get( 'https://api.wordpress.org/core/serve-happy/1.0/?php_version=' . rawurlencode( $php_version ), array( 'timeout' => 15 ) );
	if ( ! is_wp_error( $resp ) && 200 === wp_remote_retrieve_response_code( $resp ) ) {
		$info = json_decode( wp_remote_retrieve_body( $resp ), true );
		if ( is_array( $info ) ) {
			if ( isset( $info['is_secure'] ) && ! $info['is_secure'] ) {
				$php_status = 'insecure';
			} elseif ( isset( $info['is_supported'] ) && ! $info['is_supported'] ) {
				$php_status = 'outdated';
			} elseif ( isset( $info['is_supported'] ) ) {
				$php_status = 'ok';
			}
		}
	}

	// Latest patch release of this PHP branch, from php.net. If the site is on a supported,
	// secure branch but behind the latest patch, report 'patch_available'.
	$php_latest = '';
	if ( preg_match( '/^(\d+\.\d+)\.(\d+)/', $php_version, $m ) ) {
		$rel = wp_remote_get( 'https://www.php.net/releases/index.php?json&version=' . $m[1], array( 'timeout' => 15 ) );
		if ( ! is_wp_error( $rel ) && 200 === wp_remote_retrieve_response_code( $rel ) ) {
			$rj = json_decode( wp_remote_retrieve_body( $rel ), true );
			if ( is_array( $rj ) && ! empty( $rj['version'] ) && 0 === strpos( $rj['version'], $m[1] . '.' ) ) {
				$php_latest = $rj['version'];
				if ( 'ok' === $php_status && version_compare( $m[0], $php_latest, '<' ) ) {
					$php_status = 'patch_available';
				}
			}
		}
	}

	$payload = array(
		'site'           => har_site_domain(),
		'wp'             => get_bloginfo( 'version' ),
		'php'            => $php_version,
		'php_status'     => $php_status,
		'php_latest'     => $php_latest,
		'wp_latest'      => $wp_latest,
		'core_update'    => $core_update,
		'plugin_updates' => $plugin_updates,
		'theme_updates'  => $theme_updates,
	);

	$post = wp_remote_post(
		$url,
		array(
			'timeout' => 20,
			'headers' => array( 'Content-Type' => 'application/json' ),
			'body'    => wp_json_encode( $payload ),
		)
	);

	if ( is_wp_error( $post ) ) {
		$result = 'Failed: ' . $post->get_error_message();
	} else {
		$code   = wp_remote_retrieve_response_code( $post );
		$result = ( $code >= 200 && $code < 300 ) ? 'Sent OK (HTTP ' . $code . ')' : 'Failed: HTTP ' . $code;
	}
	update_option( 'har_last_result', gmdate( 'Y-m-d H:i:s' ) . ' UTC - ' . $result, false );
	return $result;
}

// Tools > HA Site Reporter (admin only): settings, last result, and a "Send report now" button.
add_action( 'admin_menu', function () {
	add_management_page( 'HA Site Reporter', 'HA Site Reporter', 'manage_options', 'ha-site-reporter', 'har_admin_page' );
} );

// Reminder on admin screens until a webhook URL has been entered.
add_action( 'admin_notices', function () {
	if ( ! current_user_can( 'manage_options' ) || '' !== har_webhook_url() ) {
		return;
	}
	$link = admin_url( 'tools.php?page=ha-site-reporter' );
	echo '<div class="notice notice-warning"><p><strong>HA Site Reporter:</strong> enter your Home Assistant webhook URL under <a href="' . esc_url( $link ) . '">Tools &gt; HA Site Reporter</a> to start reporting.</p></div>';
} );

function har_admin_page() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	$messages = array();
	$errors   = array();

	if ( isset( $_POST['har_save'] ) && check_admin_referer( 'har_save' ) ) {
		$url = esc_url_raw( trim( wp_unslash( $_POST['har_webhook_url'] ?? '' ) ), array( 'http', 'https' ) );
		if ( '' !== trim( wp_unslash( $_POST['har_webhook_url'] ?? '' ) ) && '' === $url ) {
			$errors[] = 'That does not look like a valid http(s) URL. Settings were not saved.';
		} else {
			$hours = (int) ( $_POST['har_interval_hours'] ?? HAR_DEFAULT_HOURS );
			if ( ! array_key_exists( $hours, har_interval_choices() ) ) {
				$hours = HAR_DEFAULT_HOURS;
			}
			update_option( 'har_webhook_url', $url, false );
			update_option( 'har_interval_hours', $hours, false );
			har_ensure_scheduled( true );
			$messages[] = 'Settings saved.';
		}
	}

	if ( isset( $_POST['har_send_now'] ) && check_admin_referer( 'har_send_now' ) ) {
		$messages[] = 'Report: ' . har_send_report();
	}

	echo '<div class="wrap"><h1>HA Site Reporter</h1>';
	foreach ( $errors as $e ) {
		echo '<div class="notice notice-error"><p>' . esc_html( $e ) . '</p></div>';
	}
	foreach ( $messages as $m ) {
		echo '<div class="notice notice-info"><p>' . esc_html( $m ) . '</p></div>';
	}

	echo '<h2>Settings</h2><form method="post">';
	wp_nonce_field( 'har_save' );
	echo '<table class="form-table" role="presentation">';
	echo '<tr><th scope="row"><label for="har_webhook_url">Home Assistant webhook URL</label></th><td>';
	echo '<input type="url" class="large-text" id="har_webhook_url" name="har_webhook_url" value="' . esc_attr( har_webhook_url() ) . '" placeholder="https://xxxx.ui.nabu.casa/api/webhook/..." />';
	echo '<p class="description">The webhook ID in the URL is the secret, so do not share it.</p></td></tr>';
	echo '<tr><th scope="row"><label for="har_interval_hours">Report frequency</label></th><td><select id="har_interval_hours" name="har_interval_hours">';
	foreach ( har_interval_choices() as $h => $label ) {
		echo '<option value="' . esc_attr( $h ) . '"' . selected( har_interval_hours(), $h, false ) . '>' . esc_html( $label ) . '</option>';
	}
	echo '</select><p class="description">WordPress runs scheduled tasks when the site gets visits, so the actual timing can be a little later.</p></td></tr>';
	echo '<tr><th scope="row">This site reports as</th><td><code>' . esc_html( har_site_domain() ) . '</code></td></tr>';
	echo '</table>';
	echo '<p><button class="button button-primary" name="har_save" value="1">Save settings</button></p></form>';

	echo '<h2>Status</h2>';
	echo '<p>Last report: ' . esc_html( get_option( 'har_last_result', 'none yet' ) ) . '</p>';
	echo '<p>Next scheduled: ' . esc_html( ( $t = wp_next_scheduled( 'har_report' ) ) ? gmdate( 'Y-m-d H:i:s', $t ) . ' UTC' : 'not scheduled' ) . '</p>';
	echo '<form method="post">';
	wp_nonce_field( 'har_send_now' );
	echo '<p><button class="button" name="har_send_now" value="1">Send report now</button></p></form></div>';
}
