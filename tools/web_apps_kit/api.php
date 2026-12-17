<?php
/*
 * SuperAI Web App backend  -  one file, PHP 7.4+ / 8.x + SQLite (PDO).  Works on normal cPanel / shared hosting.
 *
 *   app.json     : which modules this website has (made by SuperAI, no secrets)
 *   config.php   : secret key, data folder name, first admin login (made by SuperAI, never shown to visitors)
 *   data_xxxx/   : database + private files (CVs, attachments). Protected by .htaccess + random name.
 *   uploads/     : public pictures (products, blog, projects) uploaded in the admin panel
 *
 * Public  : meta, list, get, create, slots, book, order, track
 * Admin   : login, logout, me, stats, admin_list, admin_get, admin_save, admin_delete, admin_export, file,
 *           upload_image, settings_get, settings_save, password
 */

declare(strict_types=1);
error_reporting(E_ALL);
ini_set('display_errors', '0');

const WA_VERSION = '1.0';
const WA_TEXT_MAX = 300;
const WA_AREA_MAX = 8000;
const WA_FILE_MB = 8;
const WA_IMAGE_MB = 5;
const WA_RATE_PER_HOUR = 20;

$WA_DIR = __DIR__;

// ------------------------------------------------------------------ setup
function wa_cfg(): array {
    static $c = null;
    if ($c === null) {
        $f = $GLOBALS['WA_DIR'] . '/config.php';
        $c = is_file($f) ? (array)(include $f) : [];
        if (empty($c['data_dir'])) { $c['data_dir'] = 'data_private'; }
        if (empty($c['secret'])) { $c['secret'] = 'change-me'; }
    }
    return $c;
}

function wa_app(): array {
    static $a = null;
    if ($a === null) {
        $f = $GLOBALS['WA_DIR'] . '/app.json';
        $a = is_file($f) ? (json_decode((string)file_get_contents($f), true) ?: []) : [];
        $a += ['collections' => [], 'modules' => [], 'currency' => 'AED', 'brand' => 'Website'];
    }
    return $a;
}

function wa_data_dir(): string {
    $d = $GLOBALS['WA_DIR'] . '/' . basename(wa_cfg()['data_dir']);
    if (!is_dir($d)) {
        @mkdir($d, 0750, true);
        @mkdir($d . '/files', 0750, true);
        @file_put_contents($d . '/.htaccess', "Require all denied\nDeny from all\n");
        @file_put_contents($d . '/index.html', '');
    }
    return $d;
}

function wa_db(): PDO {
    static $db = null;
    if ($db === null) {
        $db = new PDO('sqlite:' . wa_data_dir() . '/app.sqlite');
        $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
        $db->exec('PRAGMA busy_timeout=8000');
        $db->exec('CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY AUTOINCREMENT, coll TEXT NOT NULL, ref TEXT,
                     status TEXT DEFAULT "", data TEXT NOT NULL, created INTEGER, updated INTEGER)');
        $db->exec('CREATE INDEX IF NOT EXISTS ix_rec ON records(coll, created)');
        $db->exec('CREATE UNIQUE INDEX IF NOT EXISTS ux_ref ON records(ref) WHERE ref IS NOT NULL');
        $db->exec('CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)');
        $db->exec('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, hash TEXT, role TEXT, created INTEGER)');
        $db->exec('CREATE TABLE IF NOT EXISTS hits(ip TEXT, act TEXT, t INTEGER)');
    }
    return $db;
}

function wa_setting(string $k, $default = null) {
    $st = wa_db()->prepare('SELECT v FROM settings WHERE k=?');
    $st->execute([$k]);
    $v = $st->fetchColumn();
    return $v === false ? $default : json_decode((string)$v, true);
}

function wa_setting_set(string $k, $v): void {
    wa_db()->prepare('INSERT OR REPLACE INTO settings(k,v) VALUES(?,?)')->execute([$k, json_encode($v, JSON_UNESCAPED_UNICODE)]);
}

class WaError extends Exception {}

function wa_fail(string $msg, int $code = 400): void { throw new WaError($msg, $code); }

// ------------------------------------------------------------------ helpers
function wa_coll(string $c): array {
    $cols = wa_app()['collections'];
    if (!isset($cols[$c])) { wa_fail('Unknown section.', 404); }
    return $cols[$c];
}

function wa_ip(): string { return (string)($_SERVER['REMOTE_ADDR'] ?? 'cli'); }

function wa_rate(string $act, int $max = WA_RATE_PER_HOUR): void {
    $db = wa_db();
    $now = time();
    $db->prepare('DELETE FROM hits WHERE t<?')->execute([$now - 3600]);
    $st = $db->prepare('SELECT COUNT(*) FROM hits WHERE ip=? AND act=?');
    $st->execute([wa_ip(), $act]);
    if ((int)$st->fetchColumn() >= $max) { wa_fail('Too many requests - please try again later.', 429); }
    $db->prepare('INSERT INTO hits VALUES(?,?,?)')->execute([wa_ip(), $act, $now]);
}

function wa_ref(string $prefix): string {
    $chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    for ($i = 0; $i < 20; $i++) {
        $r = $prefix . '-';
        for ($j = 0; $j < 6; $j++) { $r .= $chars[random_int(0, strlen($chars) - 1)]; }
        $st = wa_db()->prepare('SELECT 1 FROM records WHERE ref=?');
        $st->execute([$r]);
        if (!$st->fetchColumn()) { return $r; }
    }
    return $prefix . '-' . bin2hex(random_bytes(5));
}

function wa_str($v): string { return is_scalar($v) ? trim((string)$v) : ''; }

function wa_mb_cut(string $s, int $n): string {
    return function_exists('mb_substr') ? mb_substr($s, 0, $n) : substr($s, 0, $n);
}

/** Validate input against the collection fields. Returns clean data (files saved). */
function wa_clean(array $coll, array $in, array $files, bool $admin): array {
    $out = [];
    foreach ($coll['fields'] ?? [] as $f) {
        $k = (string)$f['k'];
        $type = $f['type'] ?? 'text';
        $label = $f['label'] ?? $k;
        if (!$admin && !empty($f['admin_only'])) { continue; }
        if ($type === 'file' || $type === 'image') {
            $has = isset($files[$k]) && is_array($files[$k]) && ($files[$k]['error'] ?? 4) === UPLOAD_ERR_OK;
            if ($has) {
                $out[$k] = wa_save_upload($files[$k], $type === 'image' && $admin ? 'public' : 'private', $type);
            } elseif ($admin && array_key_exists($k, $in)) {
                $out[$k] = wa_str($in[$k]);
            } elseif (!empty($f['req']) && !$admin) {
                wa_fail("Please add: $label");
            }
            continue;
        }
        $v = $in[$k] ?? null;
        if ($type === 'bool') {
            if ($v !== null) { $out[$k] = in_array($v, [true, 1, '1', 'true', 'on', 'yes'], true); }
            continue;
        }
        $s = wa_str($v);
        if ($s === '') {
            if (!empty($f['req']) && !($admin && $v === null)) { wa_fail("Please fill in: $label"); }
            if ($v !== null) { $out[$k] = ''; }
            continue;
        }
        switch ($type) {
            case 'email':
                if (!filter_var($s, FILTER_VALIDATE_EMAIL)) { wa_fail("Please enter a valid email: $label"); }
                break;
            case 'number':
                if (!is_numeric($s)) { wa_fail("Please enter a number: $label"); }
                $s = $s + 0;
                break;
            case 'date':
                if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $s)) { wa_fail("Please enter a date: $label"); }
                break;
            case 'select':
                $opts = array_map('strval', $f['options'] ?? []);
                if ($opts && !in_array($s, $opts, true) && !$admin) { wa_fail("Please choose: $label"); }
                break;
            case 'textarea':
                $s = wa_mb_cut($s, (int)($f['max'] ?? WA_AREA_MAX));
                break;
            default:
                $s = wa_mb_cut($s, (int)($f['max'] ?? WA_TEXT_MAX));
        }
        $out[$k] = $s;
    }
    return $out;
}

function wa_save_upload(array $file, string $where, string $type): string {
    $ext = strtolower(pathinfo((string)$file['name'], PATHINFO_EXTENSION));
    $okExt = $type === 'image' ? ['jpg', 'jpeg', 'png', 'webp', 'gif'] : ['pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png', 'webp', 'zip', 'xlsx', 'xls', 'txt'];
    if (!in_array($ext, $okExt, true)) { wa_fail('This file type is not allowed (' . implode(', ', $okExt) . ').'); }
    $max = ($type === 'image' ? WA_IMAGE_MB : WA_FILE_MB) * 1024 * 1024;
    if ((int)$file['size'] > $max) { wa_fail('File is too big (max ' . ($max >> 20) . ' MB).'); }
    if ($type === 'image' && function_exists('getimagesize') && !@getimagesize((string)$file['tmp_name'])) { wa_fail('This is not a picture.'); }
    $name = date('Ymd') . '_' . bin2hex(random_bytes(8)) . '.' . $ext;
    if ($where === 'public') {
        $dir = $GLOBALS['WA_DIR'] . '/uploads';
        if (!is_dir($dir)) { @mkdir($dir, 0755, true); @file_put_contents($dir . '/.htaccess', "php_flag engine off\n<FilesMatch \"\\.(php|phtml|phar)$\">\nDeny from all\n</FilesMatch>\n"); }
        $rel = 'uploads/' . $name;
    } else {
        $dir = wa_data_dir() . '/files';
        if (!is_dir($dir)) { @mkdir($dir, 0750, true); }
        $rel = 'private:' . $name;
    }
    $target = $dir . '/' . $name;
    $tmp = (string)$file['tmp_name'];
    $ok = is_uploaded_file($tmp) ? move_uploaded_file($tmp, $target) : @rename($tmp, $target);
    if (!$ok && !@copy($tmp, $target)) { wa_fail('Could not save the file.', 500); }
    return $rel;
}

function wa_row(array $r, bool $admin, array $coll): array {
    $d = json_decode((string)$r['data'], true) ?: [];
    if (!$admin) {
        foreach ($coll['fields'] ?? [] as $f) {
            if (!empty($f['private']) || !empty($f['admin_only']) || ($f['type'] ?? '') === 'file') { unset($d[$f['k']]); }
        }
    }
    $o = ['id' => (int)$r['id'], 'created' => (int)$r['created']] + $d;
    if ($admin) { $o += ['ref' => $r['ref'], 'status' => $r['status'], 'updated' => (int)$r['updated']]; }
    return $o;
}

function wa_insert(string $c, array $data, string $status, ?string $ref): array {
    $now = time();
    wa_db()->prepare('INSERT INTO records(coll,ref,status,data,created,updated) VALUES(?,?,?,?,?,?)')
        ->execute([$c, $ref, $status, json_encode($data, JSON_UNESCAPED_UNICODE), $now, $now]);
    return ['id' => (int)wa_db()->lastInsertId(), 'ref' => $ref];
}

function wa_notify(string $subject, string $body, string $customerEmail = '', string $customerBody = ''): void {
    $app = wa_app();
    $to = (string)(wa_setting('notify_email', $app['notify_email'] ?? '') ?? '');
    $from = (string)($app['from_email'] ?? ('no-reply@' . preg_replace('/^www\./', '', (string)($_SERVER['HTTP_HOST'] ?? 'localhost'))));
    $headers = "From: " . ($app['brand'] ?? 'Website') . " <$from>\r\nContent-Type: text/plain; charset=UTF-8\r\n";
    $log = wa_data_dir() . '/mail.log';
    if ($to !== '') {
        $ok = function_exists('mail') && @mail($to, '=?UTF-8?B?' . base64_encode($subject) . '?=', $body, $headers);
        @file_put_contents($log, date('c') . ' to ' . $to . ' ' . ($ok ? 'sent' : 'NOT sent') . ': ' . $subject . "\n", FILE_APPEND);
    }
    if ($customerEmail !== '' && $customerBody !== '' && filter_var($customerEmail, FILTER_VALIDATE_EMAIL)) {
        $ok = function_exists('mail') && @mail($customerEmail, '=?UTF-8?B?' . base64_encode($subject) . '?=', $customerBody, $headers);
        @file_put_contents($log, date('c') . ' to customer ' . $customerEmail . ' ' . ($ok ? 'sent' : 'NOT sent') . "\n", FILE_APPEND);
    }
}

function wa_lines(array $data): string {
    $s = '';
    foreach ($data as $k => $v) {
        if (is_array($v)) { $v = json_encode($v, JSON_UNESCAPED_UNICODE); }
        if (is_bool($v)) { $v = $v ? 'yes' : 'no'; }
        if (strpos((string)$v, 'private:') === 0) { $v = '(file attached - open the admin panel)'; }
        $s .= ucfirst(str_replace('_', ' ', (string)$k)) . ': ' . $v . "\n";
    }
    return $s;
}

function wa_admin_url(): string {
    $host = (string)($_SERVER['HTTP_HOST'] ?? '');
    $path = rtrim(dirname((string)($_SERVER['SCRIPT_NAME'] ?? '/api.php')), '/\\');
    $https = !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off';
    return $host ? (($https ? 'https://' : 'http://') . $host . $path . '/admin/') : 'admin/';
}

// ------------------------------------------------------------------ booking
function wa_booking_cfg(): array {
    $b = (array)(wa_app()['booking'] ?? []);
    $saved = wa_setting('booking', []);
    if (is_array($saved)) { $b = array_merge($b, $saved); }
    return $b + ['services' => [['name' => 'Appointment', 'minutes' => 30]], 'days' => [0, 1, 2, 3, 4, 6], 'open' => '09:00',
                 'close' => '18:00', 'slot' => 30, 'capacity' => 1, 'closed_dates' => [], 'days_ahead' => 30,
                 'tz' => 'Asia/Dubai', 'min_notice_hours' => 2];
}

function wa_tz(array $b): DateTimeZone {
    try { return new DateTimeZone((string)$b['tz']); } catch (Exception $e) { return new DateTimeZone('UTC'); }
}

function wa_service_minutes(array $b, string $service): int {
    foreach ($b['services'] as $s) {
        if (($s['name'] ?? '') === $service) { return max(5, (int)($s['minutes'] ?? $b['slot'])); }
    }
    return max(5, (int)$b['slot']);
}

/** Free start times for a date: ['10:00', '10:30', ...] */
function wa_slots(string $date, string $service = ''): array {
    $b = wa_booking_cfg();
    if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $date)) { wa_fail('Choose a date.'); }
    $tz = wa_tz($b);
    $day = DateTime::createFromFormat('!Y-m-d', $date, $tz);
    if (!$day) { wa_fail('Choose a date.'); }
    $now = new DateTime('now', $tz);
    $last = (clone $now)->modify('+' . (int)$b['days_ahead'] . ' days');
    if ($day < (clone $now)->setTime(0, 0) || $day > $last) { return []; }
    if (!in_array((int)$day->format('w'), array_map('intval', (array)$b['days']), true)) { return []; }
    if (in_array($date, (array)$b['closed_dates'], true)) { return []; }
    $len = wa_service_minutes($b, $service);
    $step = max(5, (int)$b['slot']);
    [$oh, $om] = array_map('intval', explode(':', (string)$b['open']));
    [$ch, $cm] = array_map('intval', explode(':', (string)$b['close']));
    $start = $oh * 60 + $om;
    $end = $ch * 60 + $cm;
    // existing bookings that day
    $busy = [];
    $st = wa_db()->prepare("SELECT data FROM records WHERE coll='booking' AND status NOT IN ('Cancelled','Rejected')");
    $st->execute();
    foreach ($st as $r) {
        $d = json_decode((string)$r['data'], true) ?: [];
        if (($d['date'] ?? '') !== $date) { continue; }
        [$h, $m] = array_map('intval', explode(':', (string)($d['time'] ?? '0:0')));
        $busy[] = [$h * 60 + $m, $h * 60 + $m + (int)($d['minutes'] ?? $len)];
    }
    $minStart = -1;
    if ($day->format('Y-m-d') === $now->format('Y-m-d')) {
        $minStart = (int)$now->format('H') * 60 + (int)$now->format('i') + (int)round((float)$b['min_notice_hours'] * 60);
    }
    $out = [];
    for ($t = $start; $t + $len <= $end; $t += $step) {
        if ($t < $minStart) { continue; }
        $overlap = 0;
        foreach ($busy as [$a, $z]) { if ($t < $z && $a < $t + $len) { $overlap++; } }
        if ($overlap < max(1, (int)$b['capacity'])) { $out[] = sprintf('%02d:%02d', intdiv($t, 60), $t % 60); }
    }
    return $out;
}

// ------------------------------------------------------------------ admin session
function &wa_sess(): array {
    if (!isset($GLOBALS['WA_SESSION'])) {
        if (session_status() !== PHP_SESSION_ACTIVE) {
            $https = !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off';
            session_name('wa_admin');
            session_set_cookie_params(['lifetime' => 0, 'path' => '/', 'httponly' => true, 'samesite' => 'Strict', 'secure' => $https]);
            @session_start();
        }
        $GLOBALS['WA_SESSION'] = &$_SESSION;
    }
    return $GLOBALS['WA_SESSION'];
}

function wa_require_admin(bool $csrf = true): array {
    $s = &wa_sess();
    if (empty($s['uid'])) { wa_fail('Please log in.', 401); }
    if ($csrf) {
        $h = (string)($_SERVER['HTTP_X_CSRF'] ?? ($GLOBALS['WA_CSRF'] ?? ''));
        if (!hash_equals((string)($s['csrf'] ?? ''), $h)) { wa_fail('Session expired - log in again.', 401); }
    }
    return ['id' => $s['uid'], 'email' => $s['email'] ?? '', 'role' => $s['role'] ?? 'admin'];
}

function wa_login(string $email, string $pass): array {
    wa_rate('login', 10);
    $db = wa_db();
    $email = strtolower(trim($email));
    $st = $db->prepare('SELECT * FROM users WHERE email=?');
    $st->execute([$email]);
    $u = $st->fetch();
    if (!$u) {
        // first login: the admin made by SuperAI (config.php holds a salted SHA-256 of the first password)
        $c = wa_cfg();
        $nUsers = (int)$db->query('SELECT COUNT(*) FROM users')->fetchColumn();
        if ($nUsers === 0 && !empty($c['admin_email']) && strtolower((string)$c['admin_email']) === $email
            && hash_equals((string)$c['admin_sha256'], hash('sha256', (string)$c['admin_salt'] . $pass))) {
            $db->prepare('INSERT INTO users(email,hash,role,created) VALUES(?,?,?,?)')
               ->execute([$email, password_hash($pass, PASSWORD_DEFAULT), 'admin', time()]);
            $st->execute([$email]);
            $u = $st->fetch();
        }
    } elseif (!password_verify($pass, (string)$u['hash'])) {
        $u = false;
    }
    if (!$u) { usleep(400000); wa_fail('Wrong email or password.', 401); }
    if (session_status() === PHP_SESSION_ACTIVE) { @session_regenerate_id(true); }
    $s = &wa_sess();
    $s['uid'] = (int)$u['id'];
    $s['email'] = $u['email'];
    $s['role'] = $u['role'];
    $s['csrf'] = bin2hex(random_bytes(16));
    return ['email' => $u['email'], 'role' => $u['role'], 'csrf' => $s['csrf']];
}

// ------------------------------------------------------------------ the API
function wa_handle(string $a, array $in, array $files = []): array {
    $app = wa_app();
    $cols = $app['collections'];
    switch ($a) {
        // ---------- public
        case 'meta':
            $pub = [];
            foreach ($cols as $k => $c) {
                $f = [];
                foreach ($c['fields'] ?? [] as $x) { if (empty($x['admin_only'])) { $f[] = $x; } }
                $pub[$k] = ['label' => $c['label'] ?? $k, 'kind' => $c['kind'] ?? 'submission', 'fields' => $f,
                            'public_create' => !empty($c['public_create']), 'public_list' => !empty($c['public_list'])];
            }
            $b = wa_booking_cfg();
            return ['brand' => $app['brand'], 'currency' => $app['currency'], 'modules' => $app['modules'], 'collections' => $pub,
                    'booking' => ['services' => $b['services'], 'days' => $b['days'], 'days_ahead' => $b['days_ahead'],
                                  'open' => $b['open'], 'close' => $b['close'], 'closed_dates' => $b['closed_dates']],
                    'shop' => ['payment_note' => (string)wa_setting('payment_note', $app['payment_note'] ?? ''),
                               'delivery_fee' => (float)wa_setting('delivery_fee', $app['delivery_fee'] ?? 0)]];

        case 'list':
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            if (empty($coll['public_list'])) { wa_fail('Not public.', 403); }
            $limit = max(1, min(200, (int)($in['limit'] ?? 100)));
            $st = wa_db()->prepare('SELECT * FROM records WHERE coll=? ORDER BY created DESC LIMIT 1000');
            $st->execute([$c]);
            $out = [];
            $q = strtolower(wa_str($in['q'] ?? ''));
            foreach ($st as $r) {
                $d = json_decode((string)$r['data'], true) ?: [];
                if (array_key_exists('published', $d) && !$d['published']) { continue; }
                if ($q !== '' && strpos(strtolower((string)$r['data']), $q) === false) { continue; }
                $out[] = wa_row($r, false, $coll);
                if (count($out) >= $limit) { break; }
            }
            if (($coll['sort'] ?? '') === 'order') {
                usort($out, function ($x, $y) { return ((float)($x['order'] ?? 0)) <=> ((float)($y['order'] ?? 0)); });
            }
            return ['items' => $out];

        case 'get':
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            if (empty($coll['public_list'])) { wa_fail('Not public.', 403); }
            $st = wa_db()->prepare('SELECT * FROM records WHERE coll=? AND id=?');
            $st->execute([$c, (int)($in['id'] ?? 0)]);
            $r = $st->fetch();
            $d = $r ? (json_decode((string)$r['data'], true) ?: []) : [];
            if (!$r || (array_key_exists('published', $d) && !$d['published'])) { wa_fail('Not found.', 404); }
            return ['item' => wa_row($r, false, $coll)];

        case 'create':
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            if (empty($coll['public_create'])) { wa_fail('Not allowed.', 403); }
            if (wa_str($in['website_url'] ?? '') !== '') { return ['ok' => true, 'ref' => 'OK']; }          // spam robot
            wa_rate('create_' . $c);
            $data = wa_clean($coll, $in, $files, false);
            if ($c === 'application' && !empty($data['job'])) { $data['job'] = wa_mb_cut((string)$data['job'], 200); }
            if ($c === 'subscriber') {
                $st = wa_db()->prepare("SELECT COUNT(*) FROM records WHERE coll='subscriber' AND data LIKE ?");
                $st->execute(['%' . json_encode($data['email'] ?? '') . '%']);
                if ((int)$st->fetchColumn() > 0) { return ['ok' => true, 'ref' => '', 'message' => 'You are already subscribed.']; }
            }
            $ref = !empty($coll['ref']) ? wa_ref((string)$coll['ref']) : null;
            $status = (string)(($coll['statuses'] ?? ['New'])[0] ?? 'New');
            $r = wa_insert($c, $data, $status, $ref);
            $label = $coll['one'] ?? ($coll['label'] ?? $c);
            wa_notify("New " . strtolower($label) . ($ref ? " $ref" : '') . " - " . $app['brand'],
                      wa_lines($data) . "\nOpen the admin panel: " . wa_admin_url(),
                      (string)($data['email'] ?? ''),
                      $ref ? ("Thank you, we received your request.\nYour reference: $ref\n\nYou can check the status on our website (Track).\n\n" . $app['brand']) : '');
            return ['ok' => true, 'ref' => $ref, 'message' => $coll['thanks'] ?? 'Thank you - we received it.'];

        case 'slots':
            return ['slots' => wa_slots(wa_str($in['date'] ?? ''), wa_str($in['service'] ?? ''))];

        case 'book':
            if (!isset($cols['booking'])) { wa_fail('Booking is not available.', 404); }
            if (wa_str($in['website_url'] ?? '') !== '') { return ['ok' => true, 'ref' => 'OK']; }
            wa_rate('book', 10);
            $date = wa_str($in['date'] ?? '');
            $time = wa_str($in['time'] ?? '');
            $service = wa_str($in['service'] ?? '');
            $b = wa_booking_cfg();
            if ($service === '' && !empty($b['services'][0]['name'])) { $service = (string)$b['services'][0]['name']; }
            $data = wa_clean($cols['booking'], $in, $files, false);
            $db = wa_db();
            $db->exec('BEGIN IMMEDIATE');
            try {
                if (!in_array($time, wa_slots($date, $service), true)) { wa_fail('Sorry, this time was just taken. Please choose another time.', 409); }
                $data = ['date' => $date, 'time' => $time, 'service' => $service, 'minutes' => wa_service_minutes($b, $service)] + $data;
                $ref = wa_ref((string)($cols['booking']['ref'] ?? 'BK'));
                wa_insert('booking', $data, (string)(($cols['booking']['statuses'] ?? ['Pending'])[0]), $ref);
                $db->exec('COMMIT');
            } catch (Throwable $e) {
                $db->exec('ROLLBACK');
                throw $e;
            }
            wa_notify("New booking $ref - $date $time", wa_lines($data) . "\nOpen the admin panel: " . wa_admin_url(),
                      (string)($data['email'] ?? ''),
                      "Thank you for your booking.\n\n$service\n$date at $time\nReference: $ref\n\nWe will confirm it soon.\n" . $app['brand']);
            return ['ok' => true, 'ref' => $ref, 'date' => $date, 'time' => $time, 'service' => $service];

        case 'order':
            if (!isset($cols['order'], $cols['product'])) { wa_fail('Ordering is not available.', 404); }
            if (wa_str($in['website_url'] ?? '') !== '') { return ['ok' => true, 'ref' => 'OK']; }
            wa_rate('order', 10);
            $items = $in['items'] ?? [];
            if (is_string($items)) { $items = json_decode($items, true) ?: []; }
            if (!is_array($items) || !$items) { wa_fail('Your cart is empty.'); }
            $lines = [];
            $total = 0.0;
            $db = wa_db();
            foreach (array_slice($items, 0, 100) as $it) {
                $id = (int)($it['id'] ?? 0);
                $qty = max(1, min(999, (int)($it['qty'] ?? 1)));
                $st = $db->prepare("SELECT * FROM records WHERE coll='product' AND id=?");
                $st->execute([$id]);
                $p = $st->fetch();
                $d = $p ? (json_decode((string)$p['data'], true) ?: []) : [];
                if (!$p || (array_key_exists('published', $d) && !$d['published'])) { wa_fail('A product in your cart is no longer available.'); }
                if (isset($d['stock']) && $d['stock'] !== '' && (int)$d['stock'] < $qty) { wa_fail('Not enough stock for ' . ($d['name'] ?? 'a product') . '.'); }
                $price = (float)($d['price'] ?? 0);                         // price from the database, never from the browser
                $lines[] = ['id' => $id, 'name' => (string)($d['name'] ?? ''), 'qty' => $qty, 'price' => $price, 'sum' => round($price * $qty, 2)];
                $total += $price * $qty;
            }
            $fee = (float)wa_setting('delivery_fee', $app['delivery_fee'] ?? 0);
            $data = wa_clean($cols['order'], $in, $files, false);
            $data = ['items' => $lines, 'subtotal' => round($total, 2), 'delivery' => $fee, 'total' => round($total + $fee, 2),
                     'currency' => $app['currency']] + $data;
            $ref = wa_ref((string)($cols['order']['ref'] ?? 'OR'));
            wa_insert('order', $data, (string)(($cols['order']['statuses'] ?? ['New'])[0]), $ref);
            foreach ($lines as $l) {                                           // reduce stock
                $st = $db->prepare("SELECT data FROM records WHERE coll='product' AND id=?");
                $st->execute([$l['id']]);
                $d = json_decode((string)$st->fetchColumn(), true) ?: [];
                if (isset($d['stock']) && $d['stock'] !== '') {
                    $d['stock'] = max(0, (int)$d['stock'] - $l['qty']);
                    $db->prepare('UPDATE records SET data=?, updated=? WHERE id=?')->execute([json_encode($d, JSON_UNESCAPED_UNICODE), time(), $l['id']]);
                }
            }
            $txt = '';
            foreach ($lines as $l) { $txt .= "{$l['qty']} x {$l['name']}  {$l['sum']} {$app['currency']}\n"; }
            $txt .= "Total: {$data['total']} {$app['currency']}\n";
            wa_notify("New order $ref - {$data['total']} {$app['currency']}", $txt . "\n" . wa_lines(array_diff_key($data, ['items' => 1])) .
                      "\nOpen the admin panel: " . wa_admin_url(), (string)($data['email'] ?? ''),
                      "Thank you for your order.\n\n$txt\nReference: $ref\n" . (string)wa_setting('payment_note', $app['payment_note'] ?? '') . "\n\n" . $app['brand']);
            return ['ok' => true, 'ref' => $ref, 'total' => $data['total'], 'currency' => $app['currency']];

        case 'track':
            wa_rate('track', 60);
            $ref = strtoupper(wa_str($in['ref'] ?? ''));
            $st = wa_db()->prepare('SELECT * FROM records WHERE ref=?');
            $st->execute([$ref]);
            $r = $st->fetch();
            if (!$r || $ref === '') { wa_fail('No request found with this reference.', 404); }
            $d = json_decode((string)$r['data'], true) ?: [];
            $coll = $cols[$r['coll']] ?? [];
            $o = ['ref' => $r['ref'], 'type' => $coll['label'] ?? $r['coll'], 'status' => $r['status'], 'created' => (int)$r['created'],
                  'updated' => (int)$r['updated'], 'note' => (string)($d['customer_note'] ?? '')];
            foreach (['date', 'time', 'service', 'total', 'currency', 'subject', 'job'] as $k) { if (isset($d[$k])) { $o[$k] = $d[$k]; } }
            return ['item' => $o];

        // ---------- admin
        case 'login':
            return wa_login(wa_str($in['email'] ?? ''), (string)($in['password'] ?? ''));

        case 'logout':
            $s = &wa_sess();
            $s = [];
            return ['ok' => true];

        case 'me':
            $s = &wa_sess();
            if (empty($s['uid'])) { return ['user' => null]; }
            return ['user' => ['email' => $s['email'], 'role' => $s['role']], 'csrf' => $s['csrf'] ?? ''];

        case 'stats':
            wa_require_admin();
            $out = [];
            foreach ($cols as $k => $c) {
                $st = wa_db()->prepare('SELECT status, COUNT(*) n FROM records WHERE coll=? GROUP BY status');
                $st->execute([$k]);
                $by = [];
                $n = 0;
                foreach ($st as $r) { $by[$r['status']] = (int)$r['n']; $n += (int)$r['n']; }
                $first = (string)(($c['statuses'] ?? [''])[0] ?? '');
                $out[$k] = ['label' => $c['label'] ?? $k, 'kind' => $c['kind'] ?? 'submission', 'total' => $n,
                            'new' => $first !== '' ? ($by[$first] ?? 0) : 0, 'by_status' => $by];
            }
            return ['stats' => $out, 'app' => $app, 'booking' => wa_booking_cfg()];

        case 'admin_list':
            wa_require_admin();
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            $sql = 'SELECT * FROM records WHERE coll=?';
            $args = [$c];
            if (wa_str($in['status'] ?? '') !== '') { $sql .= ' AND status=?'; $args[] = wa_str($in['status']); }
            $sql .= ' ORDER BY created DESC LIMIT 5000';
            $st = wa_db()->prepare($sql);
            $st->execute($args);
            $q = strtolower(wa_str($in['q'] ?? ''));
            $items = [];
            foreach ($st as $r) {
                if ($q !== '' && strpos(strtolower($r['data'] . ' ' . $r['ref']), $q) === false) { continue; }
                $items[] = wa_row($r, true, $coll);
            }
            return ['items' => $items];

        case 'admin_get':
            wa_require_admin();
            $st = wa_db()->prepare('SELECT * FROM records WHERE id=?');
            $st->execute([(int)($in['id'] ?? 0)]);
            $r = $st->fetch();
            if (!$r) { wa_fail('Not found.', 404); }
            return ['item' => wa_row($r, true, wa_coll((string)$r['coll'])), 'c' => $r['coll']];

        case 'admin_save':
            wa_require_admin();
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            $id = (int)($in['id'] ?? 0);
            $data = wa_clean($coll, $in, $files, true);
            foreach (['customer_note', 'admin_note'] as $k) { if (isset($in[$k])) { $data[$k] = wa_mb_cut(wa_str($in[$k]), WA_AREA_MAX); } }
            if ($c === 'booking') { foreach (['date', 'time', 'service'] as $k) { if (isset($in[$k])) { $data[$k] = wa_str($in[$k]); } } }
            $status = isset($in['status']) ? wa_mb_cut(wa_str($in['status']), 60) : null;
            if ($id > 0) {
                $st = wa_db()->prepare('SELECT * FROM records WHERE id=? AND coll=?');
                $st->execute([$id, $c]);
                $r = $st->fetch();
                if (!$r) { wa_fail('Not found.', 404); }
                $old = json_decode((string)$r['data'], true) ?: [];
                $new = array_merge($old, $data);
                wa_db()->prepare('UPDATE records SET data=?, status=COALESCE(?, status), updated=? WHERE id=?')
                       ->execute([json_encode($new, JSON_UNESCAPED_UNICODE), $status, time(), $id]);
                if ($status !== null && $status !== $r['status'] && !empty($new['email']) && !empty($in['tell_customer'])) {
                    wa_notify(($coll['label'] ?? $c) . ' ' . $r['ref'] . ': ' . $status, '', (string)$new['email'],
                              "Update on your request {$r['ref']}: $status\n" . ((string)($new['customer_note'] ?? '')) . "\n\n" . $app['brand']);
                }
                return ['ok' => true, 'id' => $id];
            }
            $ref = (($coll['kind'] ?? '') !== 'content' && !empty($coll['ref'])) ? wa_ref((string)$coll['ref']) : null;
            $r = wa_insert($c, $data, $status ?? (string)(($coll['statuses'] ?? [''])[0] ?? ''), $ref);
            return ['ok' => true, 'id' => $r['id'], 'ref' => $ref];

        case 'admin_delete':
            wa_require_admin();
            $st = wa_db()->prepare('SELECT data FROM records WHERE id=?');
            $st->execute([(int)($in['id'] ?? 0)]);
            $d = json_decode((string)$st->fetchColumn(), true) ?: [];
            foreach ($d as $v) {
                if (is_string($v) && strpos($v, 'private:') === 0) { @unlink(wa_data_dir() . '/files/' . basename(substr($v, 8))); }
            }
            wa_db()->prepare('DELETE FROM records WHERE id=?')->execute([(int)($in['id'] ?? 0)]);
            return ['ok' => true];

        case 'admin_export':
            wa_require_admin(false);                                   // download link (session cookie is SameSite=Strict)
            $c = wa_str($in['c'] ?? '');
            $coll = wa_coll($c);
            $st = wa_db()->prepare('SELECT * FROM records WHERE coll=? ORDER BY created DESC');
            $st->execute([$c]);
            $rows = [];
            $keys = ['ref', 'status', 'created'];
            foreach ($st as $r) {
                $o = wa_row($r, true, $coll);
                $o['created'] = date('Y-m-d H:i', (int)$o['created']);
                if (isset($o['items']) && is_array($o['items'])) {
                    $o['items'] = implode('; ', array_map(function ($l) { return $l['qty'] . ' x ' . $l['name']; }, $o['items']));
                }
                foreach (array_keys($o) as $k) { if (!in_array($k, $keys, true) && !in_array($k, ['id', 'updated'], true)) { $keys[] = $k; } }
                $rows[] = $o;
            }
            $fh = fopen('php://temp', 'w+');
            fwrite($fh, "\xEF\xBB\xBF");
            fputcsv($fh, $keys, ',', '"', '\\');
            foreach ($rows as $o) {
                fputcsv($fh, array_map(function ($k) use ($o) { $v = $o[$k] ?? ''; return is_array($v) ? json_encode($v) : (is_bool($v) ? ($v ? 'yes' : 'no') : (string)$v); }, $keys), ',', '"', '\\');
            }
            rewind($fh);
            return ['_csv' => stream_get_contents($fh), '_name' => $c . '_' . date('Ymd') . '.csv'];

        case 'file':
            wa_require_admin(false);
            $n = basename(wa_str($in['n'] ?? ''));
            $p = wa_data_dir() . '/files/' . $n;
            if ($n === '' || !is_file($p)) { wa_fail('File not found.', 404); }
            return ['_file' => $p];

        case 'upload_image':
            wa_require_admin();
            if (empty($files['image'])) { wa_fail('No picture.'); }
            return ['ok' => true, 'path' => wa_save_upload($files['image'], 'public', 'image')];

        case 'settings_get':
            wa_require_admin();
            return ['notify_email' => wa_setting('notify_email', $app['notify_email'] ?? ''), 'booking' => wa_booking_cfg(),
                    'payment_note' => wa_setting('payment_note', $app['payment_note'] ?? ''),
                    'delivery_fee' => wa_setting('delivery_fee', $app['delivery_fee'] ?? 0)];

        case 'settings_save':
            wa_require_admin();
            if (isset($in['notify_email'])) {
                $e = wa_str($in['notify_email']);
                if ($e !== '' && !filter_var($e, FILTER_VALIDATE_EMAIL)) { wa_fail('Notification email is not valid.'); }
                wa_setting_set('notify_email', $e);
            }
            if (isset($in['payment_note'])) { wa_setting_set('payment_note', wa_mb_cut(wa_str($in['payment_note']), 1000)); }
            if (isset($in['delivery_fee'])) { wa_setting_set('delivery_fee', (float)$in['delivery_fee']); }
            if (isset($in['booking'])) {
                $b = is_string($in['booking']) ? (json_decode($in['booking'], true) ?: []) : (array)$in['booking'];
                $clean = [];
                foreach (['open', 'close'] as $k) { if (isset($b[$k]) && preg_match('/^\d{1,2}:\d{2}$/', (string)$b[$k])) { $clean[$k] = $b[$k]; } }
                foreach (['slot', 'capacity', 'days_ahead'] as $k) { if (isset($b[$k])) { $clean[$k] = max(1, (int)$b[$k]); } }
                if (isset($b['min_notice_hours'])) { $clean['min_notice_hours'] = max(0, (float)$b['min_notice_hours']); }
                if (isset($b['days']) && is_array($b['days'])) { $clean['days'] = array_values(array_unique(array_map('intval', $b['days']))); }
                if (isset($b['closed_dates']) && is_array($b['closed_dates'])) {
                    $clean['closed_dates'] = array_values(array_filter(array_map('strval', $b['closed_dates']), function ($d) { return (bool)preg_match('/^\d{4}-\d{2}-\d{2}$/', $d); }));
                }
                if (isset($b['services']) && is_array($b['services'])) {
                    $clean['services'] = [];
                    foreach ($b['services'] as $s) {
                        if (!empty($s['name'])) { $clean['services'][] = ['name' => wa_mb_cut(wa_str($s['name']), 120), 'minutes' => max(5, (int)($s['minutes'] ?? 30)),
                                                                          'price' => wa_mb_cut(wa_str($s['price'] ?? ''), 40)]; }
                    }
                }
                wa_setting_set('booking', $clean + (array)wa_setting('booking', []));
            }
            return ['ok' => true];

        case 'password':
            $me = wa_require_admin();
            $new = (string)($in['new'] ?? '');
            if (strlen($new) < 8) { wa_fail('The new password needs at least 8 characters.'); }
            $st = wa_db()->prepare('SELECT hash FROM users WHERE id=?');
            $st->execute([$me['id']]);
            if (!password_verify((string)($in['old'] ?? ''), (string)$st->fetchColumn())) { wa_fail('The current password is wrong.'); }
            wa_db()->prepare('UPDATE users SET hash=? WHERE id=?')->execute([password_hash($new, PASSWORD_DEFAULT), $me['id']]);
            return ['ok' => true];

        case 'users':
            $me = wa_require_admin();
            if (isset($in['add_email'])) {
                if ($me['role'] !== 'admin') { wa_fail('Only the admin can add users.', 403); }
                $e = strtolower(wa_str($in['add_email']));
                $p = (string)($in['add_password'] ?? '');
                if (!filter_var($e, FILTER_VALIDATE_EMAIL) || strlen($p) < 8) { wa_fail('Email and a password of 8+ characters are needed.'); }
                wa_db()->prepare('INSERT OR REPLACE INTO users(email,hash,role,created) VALUES(?,?,?,?)')
                       ->execute([$e, password_hash($p, PASSWORD_DEFAULT), 'staff', time()]);
            }
            if (isset($in['remove_id']) && $me['role'] === 'admin' && (int)$in['remove_id'] !== (int)$me['id']) {
                wa_db()->prepare('DELETE FROM users WHERE id=?')->execute([(int)$in['remove_id']]);
            }
            return ['users' => wa_db()->query('SELECT id,email,role,created FROM users ORDER BY id')->fetchAll()];
    }
    wa_fail('Unknown action.', 404);
    return [];
}

// ------------------------------------------------------------------ web entry
if (PHP_SAPI !== 'cli' || !empty($GLOBALS['WA_WEB'])) {
    $a = preg_replace('/[^a-z_]/', '', (string)($_GET['a'] ?? ''));
    $in = $_GET;
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST') {
        $ct = (string)($_SERVER['CONTENT_TYPE'] ?? '');
        if (stripos($ct, 'application/json') !== false) {
            $j = json_decode((string)file_get_contents('php://input'), true);
            if (is_array($j)) { $in = array_merge($in, $j); }
        } else {
            $in = array_merge($in, $_POST);
        }
    } elseif (!in_array($a, ['meta', 'list', 'get', 'slots', 'track', 'me', 'file', 'admin_export'], true)) {
        http_response_code(405);
        header('Content-Type: application/json');
        echo json_encode(['ok' => false, 'error' => 'Use POST.']);
        exit;
    }
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: same-origin');
    header('Cache-Control: no-store');
    try {
        $r = wa_handle($a, $in, $_FILES);
        if (isset($r['_file'])) {
            $mime = function_exists('mime_content_type') ? (mime_content_type($r['_file']) ?: 'application/octet-stream') : 'application/octet-stream';
            header('Content-Type: ' . $mime);
            header('Content-Disposition: attachment; filename="' . basename($r['_file']) . '"');
            readfile($r['_file']);
            exit;
        }
        if (isset($r['_csv'])) {
            header('Content-Type: text/csv; charset=utf-8');
            header('Content-Disposition: attachment; filename="' . $r['_name'] . '"');
            echo $r['_csv'];
            exit;
        }
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['ok' => true] + $r, JSON_UNESCAPED_UNICODE);
    } catch (WaError $e) {
        http_response_code($e->getCode() ?: 400);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['ok' => false, 'error' => $e->getMessage()], JSON_UNESCAPED_UNICODE);
    } catch (Throwable $e) {
        http_response_code(500);
        header('Content-Type: application/json; charset=utf-8');
        @file_put_contents(wa_data_dir() . '/error.log', date('c') . ' ' . $e->getMessage() . ' @' . $e->getFile() . ':' . $e->getLine() . "\n", FILE_APPEND);
        echo json_encode(['ok' => false, 'error' => 'Server error - please try again.']);
    }
}
