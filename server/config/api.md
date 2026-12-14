# SharePointFiles Server API

Every route this server answers, apart from the pages at /login/*, /join/*, /i/{scope} and /docs/*. Generated from the code by scripts/api_docs.sh: an app's own routes get their docs the same way, and a test fails until they do.

This file is generated: do not edit it. Change the docs next to the handlers and run `scripts/api_docs.sh`.

## Contents

- [Calling the API](#calling-the-api)
- [Errors](#errors)
- [Account](#account)
- [Sign-in](#sign-in)
- [API keys](#api-keys)
- [Files](#files)
- [SharePoint](#sharepoint)
- [Admin](#admin)
- [Invite links](#invite-links)
- [Owner](#owner)
- [Webhooks](#webhooks)
- [Monitoring](#monitoring)
- [Instances](#instances)
- [Schemas](#schemas)

## Calling the API

| Way in | How |
|---|---|
| Browser session | A browser session. Its POSTs carry csrf_token in the body. The cookie's name is server.cookie_name, with the __Host- prefix while server.secure_cookies is on. |
| API key | An API key, as Authorization: Bearer <id>.<secret>. |

## Errors

An error reply is a JSON object whose `error` says what went wrong.

| Status | Meaning | Body |
|---|---|---|
| 400 | The request was refused as it stands. | [`Error`](#error) |
| 401 | Not signed in. | [`Error`](#error) |
| 403 | Not allowed, or a bad csrf_token. | [`Error`](#error) |
| 404 | No such thing, or this feature is switched off. | [`Error`](#error) |
| 409 | The record has moved on: an undo too late, or a stale edit. | [`Error`](#error) |
| 410 | Gone for good: an instance that was deleted. | [`Error`](#error) |
| 413 | Over a size or storage limit. | [`Error`](#error) |
| 429 | Too many requests. | [`Error`](#error) |
| 503 | In maintenance mode, or the instance is being restored. Retry-After says when to try again. | [`Maintenance`](#maintenance) |

## Account

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/account/login-link`](#post-apiaccountlogin-link) | A login link for yourself | browser session or API key, anyone signed in |
| POST | [`/api/account/login-link/cancel`](#post-apiaccountlogin-linkcancel) | Stop your own login link working | browser session or API key, anyone signed in |
| POST | [`/api/account/password`](#post-apiaccountpassword) | Set or clear your password | browser session only, anyone signed in |
| POST | [`/api/account/pin`](#post-apiaccountpin) | Set or clear your PIN | browser session only, anyone signed in |
| POST | [`/api/account/rename`](#post-apiaccountrename) | Rename your account | browser session or API key, anyone signed in |
| GET | [`/api/account/sessions`](#get-apiaccountsessions) | Your signed-in devices | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/revoke-others`](#post-apiaccountsessionsrevoke-others) | Sign out every other device | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/{session_id}/label`](#post-apiaccountsessionssession_idlabel) | Name one of your devices | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/{session_id}/revoke`](#post-apiaccountsessionssession_idrevoke) | Sign out one of your devices | browser session or API key, anyone signed in |
| POST | [`/api/account/shortcuts`](#post-apiaccountshortcuts) | Change your keyboard shortcuts | browser session or API key, anyone signed in |
| POST | [`/api/account/sp-writes`](#post-apiaccountsp-writes) | Let your account write to SharePoint | browser session only, anyone signed in |
| POST | [`/api/account/theme`](#post-apiaccounttheme) | Pick your theme | browser session or API key, anyone signed in |
| POST | [`/api/account/themes`](#post-apiaccountthemes) | Replace your own themes | browser session or API key, anyone signed in |
| POST | [`/api/account/two-factor/confirm`](#post-apiaccounttwo-factorconfirm) | Turn two-factor on | browser session only, anyone signed in |
| POST | [`/api/account/two-factor/disable`](#post-apiaccounttwo-factordisable) | Turn two-factor off | browser session only, anyone signed in |
| POST | [`/api/account/two-factor/start`](#post-apiaccounttwo-factorstart) | Begin two-factor setup | browser session only, anyone signed in |
| GET | [`/api/account/view-links`](#get-apiaccountview-links) | Your view links | browser session only, anyone signed in |
| POST | [`/api/account/view-links`](#post-apiaccountview-links) | Make a view link to your account | browser session only, anyone signed in |
| POST | [`/api/account/view-links/{link_id}/revoke`](#post-apiaccountview-linkslink_idrevoke) | Stop one of your view links | browser session only, anyone signed in |
| POST | [`/api/bulk/account/sessions/revoke`](#post-apibulkaccountsessionsrevoke) | Sign out one of your devices, for many at once | browser session or API key, anyone signed in |
| GET | [`/api/changes`](#get-apichanges) | Hear when what a page shows has changed | browser session only, anyone signed in |
| GET | [`/api/language`](#get-apilanguage) | The UI's text | anyone |
| POST | [`/api/logout`](#post-apilogout) | Sign out | browser session or API key, anyone signed in |
| POST | [`/api/logs/events`](#post-apilogsevents) | Record what happened on the page | browser session or API key, anyone signed in |
| GET | [`/api/me`](#get-apime) | Who am I | browser session or API key, anyone signed in |
| GET | [`/api/team`](#get-apiteam) | List team | browser session or API key, anyone signed in |

### POST /api/account/login-link

A login link for yourself

A link that signs your own account in on a browser or another device. An API key may ask only if your account let it, from a browser session (POST /api/keys/{key_id}/sign-in); its link works once, for at most 15 minutes.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`create_my_login_link`](mcp.md#create_my_login_link) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/account/login-link/cancel

Stop your own login link working

Void your account's live login link without making a new one. Devices it already signed in stay signed in. Answers with removed: 0 or 1.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`cancel_my_login_link`](mcp.md#cancel_my_login_link) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Links removed: 0 or 1. |

### POST /api/account/password

Set or clear your password

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `password_digest` | string | yes |  |  |
| `username` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `has_password` | boolean | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/pin

Set or clear your PIN

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `pin` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `has_pin` | boolean | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/rename

Rename your account

Change your own display name (1-80 characters). expect, when given, is the name you think it has now; if someone changed it meanwhile the rename is refused with the current name, so nothing is overwritten unseen.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`rename_account`](mcp.md#rename_account) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters |  |
| `expect` | string or null | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### GET /api/account/sessions

Your signed-in devices

Where your account is signed in, a page at a time: id, when it started and was last seen, the browser, and the name you gave it. Through an API key no device is current. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_my_sessions`](mcp.md#list_my_sessions) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `sessions` | array of [`Session`](#session) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/account/sessions/revoke-others

Sign out every other device

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_other_sessions`](mcp.md#revoke_my_other_sessions) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  |  |

### POST /api/account/sessions/{session_id}/label

Name one of your devices

Give one of your devices a name (at most 80 characters; empty clears it). expect, when given, is the name you think it has now.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`label_my_session`](mcp.md#label_my_session) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `label` | string | yes | at most 80 characters | At most 80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/sessions/{session_id}/revoke

Sign out one of your devices

End one of your signed-in sessions; that browser has to sign in again.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_session`](mcp.md#revoke_my_session) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/account/shortcuts

Change your keyboard shortcuts

Replace your changed keyboard shortcuts: action name to binding, such as "search": "Mod+K" (Mod is Cmd on a Mac, Ctrl elsewhere). Send the whole set; an empty binding switches a key off, and {} puts every key back to its default.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_shortcuts`](mcp.md#set_shortcuts) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `shortcuts` | map of string | yes |  | Action name to binding, such as "search": "Mod+K". Mod is Cmd on a Mac and Ctrl elsewhere. Only changed shortcuts are listed; an empty binding switches that key off. Replaces the whole set; {} puts every key back to its default. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `shortcuts` | map of string | yes |  |  |

### POST /api/account/sp-writes

Let your account write to SharePoint

Turn your own account's SharePoint writes on or off. Off by default: while it is off, sp_upload and sp_replace refuse you, from the browser, an API key or MCP alike. Only from a browser session, so nothing holding one of your keys can turn it on.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true: writes on. false: read-only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `sp_writes` | boolean | yes |  | Whether your account may write to SharePoint now. |

### POST /api/account/theme

Pick your theme

Switch to another theme from your list (or the defaults), by its id.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_theme`](mcp.md#set_theme) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme_id` | string | yes |  | A theme's id. Empty for the first in the list. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  |  |

### POST /api/account/themes

Replace your own themes

Replace your whole list of color themes (1 to 40) and pick the one you use. themes: null goes back to following the app's defaults. A theme is the Theme schema in the API reference (config/api.json): id, name, mode light|dark, accent, second, and optional colors as #rrggbb.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_themes`](mcp.md#set_themes) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme_id` | string | no |  | The theme you use. |
| `themes` | array of [`Theme`](#theme) or null | no |  | Your whole list, 1 to 40 themes. null goes back to following the app's defaults. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  |  |
| `themes` | array of [`Theme`](#theme) or null | yes |  | What you now see; null while the built-in themes apply. |
| `themes_builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes_custom` | boolean | yes |  |  |

### POST /api/account/two-factor/confirm

Turn two-factor on

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `recovery_codes` | array of string | yes |  |  |

### POST /api/account/two-factor/disable

Turn two-factor off

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/account/two-factor/start

Begin two-factor setup

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `secret` | string | yes |  |  |

### GET /api/account/view-links

Your view links

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 401, 403, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `links` | array of [`ViewLink`](#viewlink) | yes |  | Newest first, revoked and expired ones included for 30 days. |

### POST /api/account/view-links

Make a view link to your account

A link that shows your account to whoever opens it, read-only, with no sign-in. It lasts 7 days and any number of visits unless you say otherwise. The path is shown only now.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | no |  | Open the view as soon as the link is visited, without the visitor pressing Open view. Needs max_uses 0 (unlimited). Default false. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default 10080 (7 days). |
| `label` | string | no | at most 80 characters | What the link is for, shown in the list of links. At most 80 characters. |
| `max_uses` | integer or null | no | 0 to 1000 | Visits the link allows: 1-1000, or 0 (the default) for unlimited. |
| `show_banner` | boolean | no |  | Show the visitor a banner saying whose account this is, read-only, with a Stop viewing button. Default false: the view is read-only either way, with nothing saying so. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link` | [`ViewLink`](#viewlink) | yes |  |  |
| `view_path` | string | yes |  | Path of the view link. Anyone holding it sees the account read-only: treat it like a password. Shown only now. |

### POST /api/account/view-links/{link_id}/revoke

Stop one of your view links

The link stops working, and every view it has open ends.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes | 1 to 64 characters | The link's id, from the list of the account's view links. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ended` | integer | yes |  | Views it had open, now ended. |
| `link` | [`ViewLink`](#viewlink) | yes |  |  |

### POST /api/bulk/account/sessions/revoke

Sign out one of your devices, for many at once

Runs POST /api/account/sessions/{session_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_session_bulk`](mcp.md#revoke_my_session_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### GET /api/changes

Hear when what a page shows has changed

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `topics` | query | string | no |  | The topics this page watches, comma-separated: lower-case words like jobs or files, at most 32. |

**Reply 200**: Success

Text, as `text/event-stream`.

### GET /api/language

The UI's text

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

An empty object.

### POST /api/logout

Sign out

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Ends a browser session; a key has none to end. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/logs/events

Record what happened on the page

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The browser's own activity reports (track.js), not an action. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of object | yes |  |  |
| `tab` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accepted` | integer | yes |  |  |

### GET /api/me

Who am I

The account this API key belongs to, the role it acts with (role -- never higher than the key's own scope), and the account's own role.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`whoami`](mcp.md#whoami) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

[`Me`](#me).

### GET /api/team

List team

People with an active account, a page at a time: id and display name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_team`](mcp.md#list_team) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `members` | array of [`Member`](#member) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

## Sign-in

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/login`](#post-apilogin) | Redeem a login link | anyone |
| GET | [`/api/login/options`](#get-apiloginoptions) | What sign-in offers | anyone |
| POST | [`/api/login/password`](#post-apiloginpassword) | Sign in with a password | anyone |
| POST | [`/api/login/two-factor`](#post-apilogintwo-factor) | Finish a sign-in with a code | anyone |
| POST | [`/api/view`](#post-apiview) | Open a view link | anyone |

### POST /api/login

Redeem a login link

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |

**Reply 200**: Success

[`SignIn`](#signin).

### GET /api/login/options

What sign-in offers

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `passwords` | boolean | yes |  |  |
| `salt` | string | no |  |  |
| `two_factor` | boolean | yes |  |  |

### POST /api/login/password

Sign in with a password

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `password_digest` | string | yes |  |  |
| `username` | string | yes |  |  |

**Reply 200**: Success

[`SignIn`](#signin).

### POST /api/login/two-factor

Finish a sign-in with a code

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `code` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/view

Open a view link

Opens the account a view link shows, read-only, in this browser. Any session the browser held ends first. A view never asks for a two-factor code: it can change nothing. With auto, a link made without auto_open answers 409 and spends nothing.

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto` | boolean | no |  |  |
| `credential` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## API keys

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/keys`](#get-apiadminkeys) | Every key in the app | browser session only, admins |
| POST | [`/api/admin/keys`](#post-apiadminkeys) | Create a key that acts as someone else | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/delete`](#post-apiadminkeyskey_iddelete) | Delete anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/expiry`](#post-apiadminkeyskey_idexpiry) | Change when anyone's key expires | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/rename`](#post-apiadminkeyskey_idrename) | Rename anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/restore`](#post-apiadminkeyskey_idrestore) | Undo deleting anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/revoke`](#post-apiadminkeyskey_idrevoke) | Revoke anyone's key | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/keys`](#get-apiadminusersuser_idkeys) | An account's keys | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/keys`](#post-apiadminusersuser_idkeys) | Make a key for an account | browser session or API key, admins |
| GET | [`/api/keys`](#get-apikeys) | Your API keys | browser session only, anyone signed in |
| POST | [`/api/keys`](#post-apikeys) | Create an API key | browser session only, anyone signed in |
| POST | [`/api/keys/self/mint`](#post-apikeysselfmint) | Make a short-lived key for an agent | API key only, anyone signed in |
| POST | [`/api/keys/self/revoke`](#post-apikeysselfrevoke) | Revoke the calling key | API key only, anyone signed in |
| POST | [`/api/keys/self/rotate`](#post-apikeysselfrotate) | Rotate the calling key | API key only, anyone signed in |
| POST | [`/api/keys/{key_id}/delete`](#post-apikeyskey_iddelete) | Delete one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/expiry`](#post-apikeyskey_idexpiry) | Change when one of your keys expires | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/mint-keys`](#post-apikeyskey_idmint-keys) | Let one of your keys make keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/rename`](#post-apikeyskey_idrename) | Rename one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/restore`](#post-apikeyskey_idrestore) | Undo deleting one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/revoke`](#post-apikeyskey_idrevoke) | Revoke one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/rotate`](#post-apikeyskey_idrotate) | Rotate one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/sign-in`](#post-apikeyskey_idsign-in) | Let one of your keys make sign-in links | browser session only, anyone signed in |

### GET /api/admin/keys

Every key in the app

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep keys whose name or owner contains this, in any case. |
| `live` | query | string | no | one of `true` | Leave out revoked and expired keys. |
| `sort` | query | string | no | one of `display_name`, `name`, `role`, `last_used_at`, `expires_at`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/keys

Create a key that acts as someone else

Any admin may do this for an ordinary user, and only the owner for another admin. Nobody may do it for the owner. The key records who made it and shows that to the person it acts as.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer or null | no | 0 to 3650 | Absent or null: the configured default. 0: never expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | no | one of `admin`, `user`, `viewer`; default `user` |  |
| `user_id` | integer | yes | at least 1 |  |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/admin/keys/{key_id}/delete

Delete anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/keys/{key_id}/expiry

Change when anyone's key expires

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 0 to 3650 | Counted from now. 0 means it never expires. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/admin/keys/{key_id}/rename

Rename anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/keys/{key_id}/restore

Undo deleting anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/admin/keys/{key_id}/revoke

Revoke anyone's key

Stops the key at once, and every key it made, down the chain. Needs a browser session or a key with may_mint_keys (any other key gets 403 key_minting_off), which may not revoke the owner's keys.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Manages API keys, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/admin/users/{user_id}/keys

An account's keys

One account's keys, revoked and expired ones included, newest first. Each row says which key minted it (minted_by_key, empty when a person made it). Needs a browser session or a key with may_mint_keys; any other key gets 403 key_minting_off. Follows the owner ladder: nobody lists the owner's keys this way, and only the owner lists another admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Manages API keys, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |

### POST /api/admin/users/{user_id}/keys

Make a key for an account

Needs a browser session or a key the owner allowed to make keys (may_mint_keys); any other key gets 403 key_minting_off. The role is capped at the account's own; expires_in_days is required (1-365). Never for the owner. The new key records the key that made it, can never make keys or sign-in links itself, and is revoked when that key is revoked or deleted. Answers with the key and its credential, shown only now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Makes an API key, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 1 to 365 | Required: 1-365. A minted key always expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` | Capped at the account's own role. |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### GET /api/keys

Your API keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep keys whose name contains this, in any case. |
| `live` | query | string | no | one of `true` | Leave out revoked and expired keys. |
| `sort` | query | string | no | one of `name`, `role`, `last_used_at`, `expires_at`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/keys

Create an API key

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer or null | no | 0 to 3650 | Absent or null: the configured default. 0: never expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | no | one of `admin`, `user`, `viewer`; default `user` |  |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/keys/self/mint

Make a short-lived key for an agent

Makes an agent key: acts as the same account as the calling key, an hour by default (expires_in_minutes, 1-1440, never past the calling key's expiry), with the calling key's role or a lower one. Use it to call this HTTP API directly, with Authorization: Bearer <credential>, for bulk work, large data or a route that has no MCP tool. It is revoked with the calling key, cannot make agent keys itself, and a key holds at most 5 live ones. Answers the key and its credential (shown only now), the server's base_url, the API reference's address and the address that revokes it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | [`mint_api_key`](mcp.md#mint_api_key) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 1 to 1440 | 1-1440 (24 hours). Default 60. Never later than the calling key's own expiry. |
| `name` | string | no | at most 80 characters | A label for the key list. Default: Agent key. |
| `role` | string | no | one of `admin`, `user`, `viewer` | Default: the calling key's role. May be lower, never higher. |

**Reply 201**: Success

[`AgentKey`](#agentkey).

### POST /api/keys/self/revoke

Revoke the calling key

Revokes the calling key at once, with the keys, login links and invite links it made. A viewer key may call it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: Revokes the calling key: over MCP it would end the connection's own key. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/self/rotate

Rotate the calling key

Gives the calling key a new secret and answers its new credential, shown only now. The old secret stops working at once. The key's id, name, role, grants, lineage and expiry stay as they are, so the keys and links it made keep working; rotating never extends the expiry. A viewer key may call it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: Makes an API key's credential, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`RotatedKey`](#rotatedkey).

### POST /api/keys/{key_id}/delete

Delete one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/expiry

Change when one of your keys expires

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 0 to 3650 | Counted from now. 0 means it never expires. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/mint-keys

Let one of your keys make keys

The owner or an instance admin, on one of your own admin-role keys. When on, the key may make keys for other accounts (never the owner's) through POST /api/admin/users/{user_id}/keys, list them, and revoke them. Each key it makes records it, and revoking or deleting this key revokes them all.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `may_mint_keys` | boolean | yes |  | true lets this key make, list and revoke other accounts' keys, each recording this key and revoked with it. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/rename

Rename one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/restore

Undo deleting one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/revoke

Revoke one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/rotate

Rotate one of your keys

The owner only: gives one of the owner's own keys a new secret and answers its new credential, shown only now. The old secret stops working at once; nothing else about the key changes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`RotatedKey`](#rotatedkey).

### POST /api/keys/{key_id}/sign-in

Let one of your keys make sign-in links

Off by default. When on, the key may ask POST /api/account/login-link for a link that signs your account in on a browser, which then can do everything you can, including what keys may not. The link works once, for at most 15 minutes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `may_sign_in` | boolean | yes |  | true lets the key make a login link for your account: one that works once, for at most 15 minutes. |

**Reply 200**: Success

[`APIKey`](#apikey).

## Files

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/account/storage`](#get-apiaccountstorage) | Your storage | browser session or API key, anyone signed in |
| GET | [`/api/admin/files`](#get-apiadminfiles) | List everyone's files | browser session or API key, admins |
| POST | [`/api/admin/files/{file_id}/delete`](#post-apiadminfilesfile_iddelete) | Delete anyone's file | browser session only, admins |
| GET | [`/api/admin/files/{file_id}/download`](#get-apiadminfilesfile_iddownload) | Download anyone's file | browser session only, admins |
| POST | [`/api/admin/files/{file_id}/rename`](#post-apiadminfilesfile_idrename) | Rename any file | browser session only, admins |
| POST | [`/api/admin/files/{file_id}/restore`](#post-apiadminfilesfile_idrestore) | Put back a deleted file | browser session only, admins |
| GET | [`/api/admin/storage`](#get-apiadminstorage) | Storage for everyone | browser session or API key, admins |
| POST | [`/api/bulk/files/delete`](#post-apibulkfilesdelete) | Delete a file, for many at once | browser session or API key, anyone signed in |
| POST | [`/api/bulk/files/restore`](#post-apibulkfilesrestore) | Restore a deleted file, for many at once | browser session or API key, anyone signed in |
| GET | [`/api/files`](#get-apifiles) | List your files | browser session or API key, anyone signed in |
| POST | [`/api/files`](#post-apifiles) | Start an upload | browser session or API key, anyone signed in |
| GET | [`/api/files/{file_id}`](#get-apifilesfile_id) | One of your files | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/chunks/{index}`](#post-apifilesfile_idchunksindex) | Send the next piece of an upload | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/delete`](#post-apifilesfile_iddelete) | Delete a file | browser session or API key, anyone signed in |
| GET | [`/api/files/{file_id}/download`](#get-apifilesfile_iddownload) | Download one of your files | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/finish`](#post-apifilesfile_idfinish) | Finish an upload | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/rename`](#post-apifilesfile_idrename) | Rename a file | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/restore`](#post-apifilesfile_idrestore) | Restore a deleted file | browser session or API key, anyone signed in |

### GET /api/account/storage

Your storage

How many bytes your files use, and your quota (files.quota_bytes_per_user, always above 0).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`my_storage`](mcp.md#my_storage) |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `quota_bytes` | integer | yes |  |  |
| `used_bytes` | integer | yes |  |  |

### GET /api/admin/files

List everyone's files

Every account's files, a page at a time, with whose each one is (user_id, user_name). next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_files`](mcp.md#admin_list_files) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep files whose name or owner contains this, in any case. |
| `sort` | query | string | no | one of `name`, `user_name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `files` | array of object | yes |  |  |
| `files[].chunks` | integer | yes |  |  |
| `files[].created_at` | string (date-time) | yes |  |  |
| `files[].id` | string | yes |  |  |
| `files[].name` | string | yes |  |  |
| `files[].received` | integer | yes |  |  |
| `files[].size` | integer | yes |  |  |
| `files[].state` | string | yes | one of `uploading`, `ready` |  |
| `files[].type` | string | yes |  |  |
| `files[].user_id` | integer | yes |  |  |
| `files[].user_name` | string | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/files/{file_id}/delete

Delete anyone's file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/admin/files/{file_id}/download

Download anyone's file

Written to the activity log when the file is someone else's.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Reply 200**: The file, always as an attachment

Raw bytes, as `application/octet-stream`.

### POST /api/admin/files/{file_id}/rename

Rename any file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes |  | Cleaned like an upload's name. 1-255 bytes. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  | As stored. |
| `ok` | boolean | yes |  |  |

### POST /api/admin/files/{file_id}/restore

Put back a deleted file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

### GET /api/admin/storage

Storage for everyone

How many bytes everyone's files use together, and this instance's storage limit (0 for none).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_storage`](mcp.md#admin_storage) |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `quota_bytes` | integer | yes |  | The instance's storage limit, or 0 for none. |
| `used_bytes` | integer | yes |  |  |

### POST /api/bulk/files/delete

Delete a file, for many at once

Runs POST /api/files/{file_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_delete_bulk`](mcp.md#files_delete_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/files/restore

Restore a deleted file, for many at once

Runs POST /api/files/{file_id}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_restore_bulk`](mcp.md#files_restore_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### GET /api/files

List your files

Your uploaded files, a page at a time: id, name, type, size, state (always ready: a file still uploading is not listed) and when. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_list`](mcp.md#files_list) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep files whose name contains this, in any case. |
| `sort` | query | string | no | one of `name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `files` | array of [`File`](#file) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/files

Start an upload

Then send each piece in order and finish. A file over files.max_file_bytes, or one that would pass files.quota_bytes_per_user, is a 409.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_start_upload`](mcp.md#files_start_upload) |
| Errors | 400, 401, 403, 404, 409, 413, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes |  |  |
| `size` | integer | yes | at least 0 |  |
| `type` | string | no |  | Shown in the list. Downloads are always application/octet-stream. |

**Reply 201**: Created

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunk_bytes` | integer | yes |  | Every piece but the last is exactly this long. |
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### GET /api/files/{file_id}

One of your files

One file: its details, and for an unfinished upload how many pieces have arrived (received), which is where to resume.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_get`](mcp.md#files_get) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunk_bytes` | integer | yes |  | Every piece but the last is exactly this long. |
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### POST /api/files/{file_id}/chunks/{index}

Send the next piece of an upload

The body is the raw bytes. Pieces go in order, from 0. A browser session sends its csrf token in the X-CSRF-Token header. A 409 carries received, the piece to send next. Counts against server.rate_limit_upload_max.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: File bytes: MCP messages are JSON, and clients cap their size. files_start_upload says where to send each piece, with the same key. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `index` | path | integer | yes | at least 0 |  |
| `X-CSRF-Token` | header | string | no |  | From GET /api/me. Browser sessions only. |

**Request body**

Raw bytes, as `application/octet-stream`.

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `received` | integer | yes |  |  |

### POST /api/files/{file_id}/delete

Delete a file

Move one of your files to the bin. It can be restored for ten minutes; after that it is gone.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_delete`](mcp.md#files_delete) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/files/{file_id}/download

Download one of your files

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_download_url`](mcp.md#files_download_url) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Reply 200**: The file, always as an attachment

Raw bytes, as `application/octet-stream`.

### POST /api/files/{file_id}/finish

Finish an upload

Seal an upload once every piece has arrived; the file is then ready to download. Asked again, it answers the same. If pieces are missing it says how many arrived (received).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_finish_upload`](mcp.md#files_finish_upload) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

### POST /api/files/{file_id}/rename

Rename a file

Give one of your files a new name. expect, when given, is the name you think it has now; a rename made meanwhile is refused with the current name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_rename`](mcp.md#files_rename) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes |  | Cleaned like an upload's name. 1-255 bytes. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  | As stored. |
| `ok` | boolean | yes |  |  |

### POST /api/files/{file_id}/restore

Restore a deleted file

Bring back a file you deleted, while it is still in the bin and your storage quota has room.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_restore`](mcp.md#files_restore) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

## SharePoint

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/admin/sp/accounts/{name}/check`](#post-apiadminspaccountsnamecheck) | Check a Microsoft account's sign-in | browser session or API key, admins |
| POST | [`/api/admin/sp/accounts/{name}/default`](#post-apiadminspaccountsnamedefault) | Make a Microsoft account the default | browser session or API key, admins |
| POST | [`/api/admin/sp/accounts/{name}/delete`](#post-apiadminspaccountsnamedelete) | Delete a Microsoft account | browser session or API key, admins |
| POST | [`/api/admin/sp/accounts/{name}/restore`](#post-apiadminspaccountsnamerestore) | Put a deleted Microsoft account back | browser session or API key, admins |
| GET | [`/api/admin/sp/app`](#get-apiadminspapp) | The Microsoft app | browser session or API key, admins |
| POST | [`/api/admin/sp/client-secret`](#post-apiadminspclient-secret) | Set the Microsoft app's client secret | browser session only, admins |
| POST | [`/api/admin/sp/import`](#post-apiadminspimport) | Import a sharepointfiles config.yaml | browser session only, admins |
| POST | [`/api/admin/sp/remotes`](#post-apiadminspremotes) | Add a remote | browser session or API key, admins |
| POST | [`/api/admin/sp/remotes/{name}/delete`](#post-apiadminspremotesnamedelete) | Delete a remote | browser session or API key, admins |
| POST | [`/api/admin/sp/remotes/{name}/restore`](#post-apiadminspremotesnamerestore) | Put a deleted remote back | browser session or API key, admins |
| POST | [`/api/admin/sp/remotes/{name}/writable`](#post-apiadminspremotesnamewritable) | Make a remote writable or read-only | browser session only, admins |
| POST | [`/api/admin/sp/signin/finish`](#post-apiadminspsigninfinish) | Finish a Microsoft sign-in | browser session only, admins |
| POST | [`/api/admin/sp/signin/start`](#post-apiadminspsigninstart) | Start a Microsoft sign-in | browser session only, admins |
| POST | [`/api/admin/sp/writes`](#post-apiadminspwrites) | Turn SharePoint writes on or off for everyone | browser session only, admins |
| POST | [`/api/bulk/admin/sp/accounts/delete`](#post-apibulkadminspaccountsdelete) | Delete a Microsoft account, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/sp/accounts/restore`](#post-apibulkadminspaccountsrestore) | Put a deleted Microsoft account back, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/sp/remotes/delete`](#post-apibulkadminspremotesdelete) | Delete a remote, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/sp/remotes/restore`](#post-apibulkadminspremotesrestore) | Put a deleted remote back, for many at once | browser session or API key, admins |
| GET | [`/api/sp/accounts`](#get-apispaccounts) | List Microsoft accounts | browser session or API key, anyone signed in |
| GET | [`/api/sp/docx`](#get-apispdocx) | Read a Word document | browser session or API key, anyone signed in |
| GET | [`/api/sp/download`](#get-apispdownload) | Get a file's download address | browser session or API key, anyone signed in |
| GET | [`/api/sp/item`](#get-apispitem) | Look up a file or folder | browser session or API key, anyone signed in |
| GET | [`/api/sp/items`](#get-apispitems) | List files | browser session or API key, anyone signed in |
| GET | [`/api/sp/libraries`](#get-apisplibraries) | List a site's libraries | browser session or API key, anyone signed in |
| GET | [`/api/sp/media`](#get-apispmedia) | Read pictures and fonts from a presentation or document | browser session or API key, anyone signed in |
| GET | [`/api/sp/pptx`](#get-apisppptx) | Read a presentation | browser session or API key, anyone signed in |
| GET | [`/api/sp/remotes`](#get-apispremotes) | List remotes | browser session or API key, anyone signed in |
| GET | [`/api/sp/render`](#get-apisprender) | Render a presentation, document or spreadsheet | browser session or API key, anyone signed in |
| POST | [`/api/sp/replace`](#post-apispreplace) | Replace a file's content | browser session or API key, anyone signed in |
| POST | [`/api/sp/upload`](#post-apispupload) | Upload a new file | browser session or API key, anyone signed in |
| GET | [`/api/sp/xlsx`](#get-apispxlsx) | Read an Excel workbook | browser session or API key, anyone signed in |

### POST /api/admin/sp/accounts/{name}/check

Check a Microsoft account's sign-in

Refresh the account's sign-in now. 409 says it no longer works and why.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_check_account`](mcp.md#sp_check_account) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 40 characters | The Microsoft account's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `username` | string | yes |  |  |

### POST /api/admin/sp/accounts/{name}/default

Make a Microsoft account the default

The account used when a call names none and nothing else decides: me, a site's libraries, a new remote.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_set_default_account`](mcp.md#sp_set_default_account) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 40 characters | The Microsoft account's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/sp/accounts/{name}/delete

Delete a Microsoft account

Forget an account and its sign-in. Refused while a remote reads through it. It can be put back for ten minutes, after which its token is gone for good.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_delete_account`](mcp.md#sp_delete_account) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 40 characters | The Microsoft account's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/sp/accounts/{name}/restore

Put a deleted Microsoft account back

Undo deleting a Microsoft account, within ten minutes of it.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_restore_account`](mcp.md#sp_restore_account) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 40 characters | The Microsoft account's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/admin/sp/app

The Microsoft app

The Microsoft app accounts sign in through: its id, tenant and scopes (sharepoint in config.yaml), and whether its client secret is set.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_app_status`](mcp.md#sp_app_status) |
| Errors | 401, 403, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `client_id` | string | yes |  |  |
| `has_client_secret` | boolean | yes |  | Whether the client secret is set. It is never shown. |
| `redirect_uri` | string | yes |  |  |
| `scopes` | string | yes |  |  |
| `tenant` | string | yes |  |  |
| `write_enabled` | boolean | yes |  | sharepoint.write_enabled: whether writable remotes take uploads. |
| `write_scopes` | string | yes |  | The scopes asked for when writing, and by a sign-in while writing is on. |
| `writes_on` | boolean | yes |  | The admins' switch for everyone (POST /api/admin/sp/writes). Writes need it and write_enabled both. |

### POST /api/admin/sp/client-secret

Set the Microsoft app's client secret

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `client_secret` | string | yes | 1 to 512 characters | For rclone's app: the output of rclone reveal on rclone's hidden secret. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/sp/import

Import a sharepointfiles config.yaml

Bring the accounts and remotes of a sharepointfiles CLI config.yaml over. Each account's sign-in is checked first, with this server's read-only scopes; only ones that work are saved. The remotes become user_id's own (default yours).

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `replace_remotes` | boolean | no |  | Replace a remote of the same name that reads another drive. Default: keep it. |
| `text` | string | yes | 1 to 1000000 characters | A sharepointfiles config/config.yaml, as text. |
| `user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | array of object | yes |  |  |
| `accounts[].detail` | string | yes |  |  |
| `accounts[].name` | string | yes |  |  |
| `accounts[].status` | string | yes | one of `added`, `updated`, `skipped`, `failed` |  |
| `accounts[].username` | string | yes |  |  |
| `client_secret` | string | yes | one of `set`, `kept`, `missing` | set: taken from the config. kept: the server already had one. |
| `remotes` | array of object | yes |  |  |
| `remotes[].account` | string | yes |  |  |
| `remotes[].detail` | string | yes |  |  |
| `remotes[].name` | string | yes |  |  |
| `remotes[].status` | string | yes | one of `added`, `updated`, `skipped` |  |

### POST /api/admin/sp/remotes

Add a remote

Name a drive so one person (user_id, default you) can read it as a target: an account's OneDrive, any drive by id, or a library on a SharePoint site. Only that person sees and uses it. Their remote of the same name is replaced.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_add_remote`](mcp.md#sp_add_remote) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | no | at most 40 characters | The Microsoft account it reads through. Default: the default account. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `drive_id` | string | no | at most 200 characters | For kind drive. |
| `host` | string | no | at most 253 characters | For kind site: contoso.sharepoint.com. |
| `kind` | string | yes | one of `me`, `drive`, `site` | me: the account's own OneDrive. drive: any drive by drive_id. site: a library on a SharePoint site (host, site, library). |
| `library` | string | no | at most 200 characters | For kind site: the library's name, when the site has several. |
| `name` | string | yes | 1 to 60 characters | The remote's name: letters, digits, dots, dashes and underscores. Not me. |
| `site` | string | no | at most 400 characters | For kind site: sites/MyLab. |
| `user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created` | boolean | yes |  | false when it replaced a remote of the same name. |
| `remote` | [`Remote`](#remote) | yes |  |  |

### POST /api/admin/sp/remotes/{name}/delete

Delete a remote

Stop naming a drive. Nothing on the drive changes. It can be put back for ten minutes.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_delete_remote`](mcp.md#sp_delete_remote) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 60 characters | The remote's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/sp/remotes/{name}/restore

Put a deleted remote back

Undo deleting a remote, within ten minutes of it.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_restore_remote`](mcp.md#sp_restore_remote) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 60 characters | The remote's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/sp/remotes/{name}/writable

Make a remote writable or read-only

Let users and admins upload into the remote's drive and replace files there (POST /api/sp/upload and /api/sp/replace, while sharepoint.write_enabled is on), or stop them. Only from an admin's own browser session: a key that could do it could widen what every key may write to. Adding the remote again makes it read-only.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | 1 to 60 characters | The remote's name. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |
| `writable` | boolean | yes |  | true: the remote takes uploads while sharepoint.write_enabled is on. false: read-only again. |

**Reply 200**: Success

[`Remote`](#remote).

### POST /api/admin/sp/signin/finish

Finish a Microsoft sign-in

Save the sign-in started by POST /api/admin/sp/signin/start, from the address the browser ended on.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `address` | string | yes | 1 to 8000 characters | The whole address the browser ended on after signing in. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `created` | boolean | yes |  |  |
| `username` | string | yes |  |  |

### POST /api/admin/sp/signin/start

Start a Microsoft sign-in

Sign a Microsoft account in on the server. Open authorize_url, sign in, and paste the address the browser ends on (http://localhost:53682/?code=...) to finish.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes | 1 to 40 characters | The name to save it as. An existing name takes a new sign-in, as the same Microsoft user only. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `authorize_url` | string | yes |  | Open this, and sign in with Microsoft. |
| `expires_in_seconds` | integer | yes |  |  |
| `redirect_uri` | string | yes |  | Where Microsoft sends the browser afterwards. That page does not load: copy its address. |

### POST /api/admin/sp/writes

Turn SharePoint writes on or off for everyone

The admins' switch for every account: while it is off, no one may write, whatever their own switch says. Off by default. sharepoint.write_enabled in config.yaml stays the ceiling: while that is off, this answers 404.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true: writes on. false: read-only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | boolean | yes |  | Whether SharePoint writes are on for everyone here. |

### POST /api/bulk/admin/sp/accounts/delete

Delete a Microsoft account, for many at once

Runs POST /api/admin/sp/accounts/{name}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_delete_account_bulk`](mcp.md#sp_delete_account_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].name` | string | yes | 1 to 40 characters | The Microsoft account's name. |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/sp/accounts/restore

Put a deleted Microsoft account back, for many at once

Runs POST /api/admin/sp/accounts/{name}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_restore_account_bulk`](mcp.md#sp_restore_account_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].name` | string | yes | 1 to 40 characters | The Microsoft account's name. |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/sp/remotes/delete

Delete a remote, for many at once

Runs POST /api/admin/sp/remotes/{name}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_delete_remote_bulk`](mcp.md#sp_delete_remote_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].name` | string | yes | 1 to 60 characters | The remote's name. |
| `items[].user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/sp/remotes/restore

Put a deleted remote back, for many at once

Runs POST /api/admin/sp/remotes/{name}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`sp_restore_remote_bulk`](mcp.md#sp_restore_remote_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].name` | string | yes | 1 to 60 characters | The remote's name. |
| `items[].user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.user_id` | integer | no | at least 0 | Whose remote: an account's id. Default: your own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### GET /api/sp/accounts

List Microsoft accounts

The Microsoft accounts this server reads SharePoint and OneDrive through, a page at a time, and whether each one's sign-in still works.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_list_accounts`](mcp.md#sp_list_accounts) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | array of [`MSAccount`](#msaccount) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### GET /api/sp/docx

Read a Word document

The text of a .docx in reading order, as blocks: paragraphs (with their style, heading level, list label as Word numbers it, pictures, comment and note references) and tables (every cell, with spans and merges), text boxes after the paragraph they sit in; plus comments with their authors, footnotes, endnotes, headers and footers, document properties and embedded fonts. detail=markdown gives the same as one Markdown string. detail=outline gives only the headings, each with the range of blocks it heads, its word count and a hash. Tracked changes read as accepted; field codes are left out and their results kept. Read in place with HTTP range requests: only the XML parts are fetched, never pictures or the whole file. A .doc (Word 97-2003) cannot be read here: sp_render draws it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_read_docx`](mcp.md#sp_read_docx) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `detail` | query | string | no | one of `text`, `markdown`, `outline`; default `text` | text (the default): the blocks, with comments, footnotes, endnotes, headers and footers. markdown: the same document as one Markdown string (headings, lists, tables, bold, italic, links, pictures as their parts, footnotes). outline: only the headings, each with the blocks it heads, its word count and a hash: small, and the way to see what changed. |
| `blocks` | query | string | no | at most 2000 characters | With text or markdown, only these blocks, by number from 1, comma-separated, ranges allowed: 1,3,10-20 or 40- (to the end). Take the ranges from an outline's sections. Default: every block. |
| `if_none_match` | query | string | no | at most 400 characters | A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `block_count` | integer | no |  | Blocks in the whole document. |
| `blocks` | array of [`DocxBlock`](#docxblock) | no |  |  |
| `comments` | array of [`DocxNote`](#docxnote) | no |  |  |
| `ctag` | string | yes |  | Changes whenever the content changes: pass it back as if_none_match. |
| `drive_id` | string | yes |  |  |
| `embedded_fonts` | array of [`DocxEmbeddedFont`](#docxembeddedfont) | no |  |  |
| `endnotes` | array of [`DocxNote`](#docxnote) | no |  |  |
| `etag` | string | yes |  |  |
| `footnotes` | array of [`DocxNote`](#docxnote) | no |  |  |
| `hash` | string | no |  | 16 hex characters that change when any block does. |
| `headers` | array of [`DocxHeader`](#docxheader) | no |  | Headers and footers, each once. |
| `item_id` | string | yes |  |  |
| `markdown` | string | no |  |  |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `properties` | [`DocxProperties`](#docxproperties) | no |  |  |
| `sections` | array of [`DocxSection`](#docxsection) | no |  |  |
| `size` | integer | yes |  | Bytes. |
| `unchanged` | boolean | no |  | True when if_none_match was the current ctag; then nothing is read or sent. |
| `web_url` | string | yes |  |  |

### GET /api/sp/download

Get a file's download address

Any file's metadata and a short-lived, pre-authenticated address that returns its whole content to a plain GET with no headers (curl -o file URL). The address works for anyone who holds it until it expires, in about an hour (approximate), so it must not be shared or logged. Folders are refused.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_download_url`](mcp.md#sp_download_url) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `if_none_match` | query | string | no | at most 400 characters | A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `ctag` | string | yes |  | Changes whenever the content changes: pass it back as if_none_match. |
| `download_url` | string | no |  | A short-lived, pre-authenticated address: a plain GET with no headers returns the whole file. Anyone holding it can download the file until it expires, so never share or log it. |
| `drive_id` | string | yes |  |  |
| `etag` | string | yes |  |  |
| `expires_in_seconds` | integer | no |  | About how long download_url works; approximate, set by Microsoft. |
| `item_id` | string | yes |  |  |
| `mime_type` | string | yes |  |  |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `size` | integer | yes |  | Bytes. |
| `unchanged` | boolean | no |  | True when if_none_match was the current ctag; then there is no download_url. |

### GET /api/sp/item

Look up a file or folder

One file or folder: where it is, its ids, size, when it changed, and its etag and ctag. Turns a sharing link into the item it points at.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_get_item`](mcp.md#sp_get_item) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | Required. What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |

**Reply 200**: Success

[`Item`](#item).

### GET /api/sp/items

List files

What is in a folder, a library or a OneDrive, or everything below it with recursive, a page at a time. A file target lists just that file.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_list_items`](mcp.md#sp_list_items) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `target` | query | string | no | at most 4000 characters | Required. What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `recursive` | query | boolean | no |  | Everything below the folder, not just what is in it. Stops at sharepoint.walk_max_items. |
| `ext` | query | string | no | at most 200 characters | Only files ending in one of these, comma-separated: .pptx or pptx,docx. Leaves folders out. |
| `files_only` | query | boolean | no |  | Leave folders out. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of [`Item`](#item) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `target` | [`Item`](#item) | yes |  | What target named. |
| `total` | integer | yes |  |  |
| `truncated` | boolean | yes |  | Whether a recursive listing stopped at its limit before the end. |

### GET /api/sp/libraries

List a site's libraries

The document libraries of one SharePoint site.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_list_libraries`](mcp.md#sp_list_libraries) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `host` | query | string | no | at most 253 characters | Required. The SharePoint host: contoso.sharepoint.com. |
| `site` | query | string | no | at most 400 characters | Required. The site's path: sites/MyLab. |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `libraries` | array of [`Library`](#library) | yes |  |  |

### GET /api/sp/media

Read pictures and fonts from a presentation or document

The bytes of some parts of a .pptx or .docx (pictures, embedded fonts; any zip entry of an Office file), base64 in the reply, read in place with HTTP range requests: only those zip entries are fetched. At most 4 MB together per call; more is refused, saying each part's size. With fonts=ttf, embedded fonts come back as plain TrueType.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_media`](mcp.md#sp_media) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `parts` | query | string | no | at most 4000 characters | Required. The parts to fetch, comma-separated, as sp_read_pptx with detail=layout or sp_read_docx names them: ppt/media/image3.png,ppt/fonts/font1.fntdata or word/media/image1.png (or xl/media/... in a workbook). At most 50, and 4 MB together. |
| `fonts` | query | string | no | one of `raw`, `ttf`; default `raw` | raw (the default): font parts as stored, usually compressed Embedded OpenType that browsers cannot load. ttf: each font part unpacked to a plain TrueType font (font/ttf) a browser's @font-face or any OS can use. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ctag` | string | yes |  |  |
| `etag` | string | yes |  |  |
| `name` | string | yes |  |  |
| `parts` | array of [`MediaPart`](#mediapart) | yes |  |  |
| `total_bytes` | integer | yes |  |  |

### GET /api/sp/pptx

Read a presentation

The text on every slide of a .pptx, or with detail=layout everything needed to redraw it: slide size, theme fonts and colors, embedded fonts, and per slide its layout, background, notes and shapes in z-order with positions, fills, lines, text runs (fonts, sizes, colors, superscript), tables (every cell kept) and pictures. Read in place with HTTP range requests: only the XML parts are fetched, never media or the whole file. Every slide has a stable id; detail=index lists each slide's id, title and hash cheaply, and slides= limits text or layout to some slides.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_read_pptx`](mcp.md#sp_read_pptx) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `detail` | query | string | no | one of `text`, `layout`, `index`; default `text` | text (the default): each slide's paragraphs. layout: also the slide size, theme, embedded fonts, and per slide its layout, background, notes and every shape's position, fill, line, text runs with resolved fonts and colors, tables and pictures. index: only each slide's number, id, part, title, hash and hidden, plus slide_size and theme_hash: small, and the way to see what changed. |
| `slides` | query | string | no | at most 2000 characters | With detail=text or layout, read only these slides, comma-separated: id:256 is the slide with that id (stable when slides are moved), a bare number such as 3 is the slide's place in the deck, from 1. Such as 3,id:257. Only their parts are fetched. A slide the deck lacks is refused. Default: every slide. |
| `if_none_match` | query | string | no | at most 400 characters | A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `ctag` | string | yes |  | Changes whenever the content changes: pass it back as if_none_match. |
| `drive_id` | string | yes |  |  |
| `embedded_fonts` | array of [`PptxEmbeddedFont`](#pptxembeddedfont) | no |  |  |
| `etag` | string | yes |  |  |
| `item_id` | string | yes |  |  |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `size` | integer | yes |  | Bytes. |
| `slide_size` | [`PptxSlideSize`](#pptxslidesize) | no |  |  |
| `slides` | array of [`Slide`](#slide) | no |  |  |
| `theme` | [`PptxTheme`](#pptxtheme) | no |  | The first slide master's theme. |
| `theme_hash` | string | no |  | With detail=layout or index, 16 hex characters that change when the deck's look does: presentation.xml, its masters, themes and embedded fonts. |
| `unchanged` | boolean | no |  | True when if_none_match was the current ctag; then no slides are read or sent. |
| `web_url` | string | yes |  |  |

### GET /api/sp/remotes

List remotes

Your own named drives (SharePoint libraries and OneDrives), a page at a time. Each person has their own remotes; an admin may list another person's with user_id.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_list_remotes`](mcp.md#sp_list_remotes) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `user_id` | query | integer | no | at least 0 | Admins only: whose remotes to list. Default: your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `remotes` | array of [`Remote`](#remote) | yes |  |  |
| `total` | integer | yes |  |  |

### GET /api/sp/render

Render a presentation, document or spreadsheet

A true picture of an Office file: Microsoft converts it to a PDF, and its pages come back as PNG images (the default, each width pixels wide, 1280 unless asked) or as that PDF. Works for presentations (.pptx, .ppt, .ppsx, .potx, .odp and the like: one page per slide), documents (.docx, .doc, .odt, .rtf) and spreadsheets (.xlsx, .xls, .ods, .csv: the sheets as Excel would print them, so a wide sheet may span several pages and a print area limits what is drawn). Fonts, pictures, charts and effects are drawn as Office draws them, which the text and layout of sp_read_pptx cannot promise. The first call for a file takes up to a minute while Microsoft converts it; the PDF is then kept on the server until the file changes, so asking for other pages is quick. A reply carries at most 4 MB of images: when more was asked for, the first pages are returned with truncated: true and next_pages naming the rest. Page numbers are the PDF's; if Microsoft leaves a presentation's hidden slides out, page_count is smaller than the deck's slide count and the numbers skip them.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_render`](mcp.md#sp_render) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `format` | query | string | no | one of `pdf`, `png`; default `png` | png (the default): each requested page as a PNG image. pdf: the whole file as one PDF, when it is at most 4 MB. |
| `pages` | query | string | no | at most 1000 characters | With format=png: which pages (a presentation's slides), 1-based, comma-separated, ranges allowed: 1,3,5-7. Empty: all of them. Ignored for pdf. |
| `width` | query | integer | no | 200 to 3840; default `1280` | With format=png: the width of each image in pixels, 200 to 3840. Default 1280. |
| `if_none_match` | query | string | no | at most 400 characters | A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `ctag` | string | yes |  | Changes whenever the content changes: pass it back as if_none_match. |
| `drive_id` | string | yes |  |  |
| `etag` | string | yes |  |  |
| `format` | string | no |  | pdf or png, as asked. |
| `item_id` | string | yes |  |  |
| `kind` | string | yes |  | presentation, document or spreadsheet, from the file's extension. |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `next_pages` | array of integer | no |  | When truncated: the pages not returned, to ask for in the next call. |
| `page_count` | integer | no |  | Pages in Microsoft's PDF: a presentation's slides, a document's pages, a spreadsheet's printed pages. |
| `pages` | array of [`RenderedPage`](#renderedpage) | no |  | With format=png: the images, in the order asked. |
| `pdf_base64` | string | no |  | With format=pdf: the PDF, base64. |
| `pdf_size` | integer | no |  | With format=pdf: bytes of the PDF. |
| `size` | integer | yes |  | Bytes of the file. |
| `truncated` | boolean | no |  | True when the images would have passed 4 MB together: only the first ones are here, and next_pages names the rest. |
| `unchanged` | boolean | no |  | True when if_none_match was the current ctag; then nothing is converted or sent. |

### POST /api/sp/replace

Replace a file's content

Write one of your files on this server over an existing SharePoint or OneDrive file, keeping its name, address and sharing. if_match must be the etag of the version being replaced: if the file changed since, nothing is written and the answer is 409. SharePoint keeps the old version in the file's version history. Only in a remote an admin has marked writable, and only while sharepoint.write_enabled is on.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_replace`](mcp.md#sp_replace) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | no | at most 40 characters | The Microsoft account to find the destination with. The write itself always goes through the writable remote's own account. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `drive_id` | string | no | at most 200 characters | With item_id, instead of a target: from sp_list_items or sp_get_item. |
| `file_id` | string | yes | 1 to 100 characters | Required. One of your own finished files on this server, from files_start_upload / files_finish_upload (POST /api/files): its bytes are what is written. |
| `if_match` | string | yes | 1 to 400 characters | Required. The etag (or ctag) of the version being replaced, from sp_get_item or sp_list_items. If the file changed since, nothing is written and the answer is 409. |
| `item_id` | string | no | at most 200 characters |  |
| `target` | string | no | at most 4000 characters | The file to replace. What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. Or leave it out and give drive_id and item_id. |

**Reply 200**: Success

[`Item`](#item).

### POST /api/sp/upload

Upload a new file

Put one of your files on this server into a SharePoint or OneDrive folder as a new file. Only into a remote an admin has marked writable, and only while sharepoint.write_enabled is on. A name already taken is a 409 unless conflict is rename; this never overwrites.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_upload`](mcp.md#sp_upload) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | no | at most 40 characters | The Microsoft account to find the destination with. The write itself always goes through the writable remote's own account. |
| `conflict` | string | no | one of `fail`, `rename`; default `fail` | When the name is taken: fail (409, the default), or rename (SharePoint picks "name 1.ext"). To overwrite a file, use sp_replace with its etag. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `drive_id` | string | no | at most 200 characters | With item_id, instead of a target: from sp_list_items or sp_get_item. |
| `file_id` | string | yes | 1 to 100 characters | Required. One of your own finished files on this server, from files_start_upload / files_finish_upload (POST /api/files): its bytes are what is written. |
| `folder` | string | no | at most 4000 characters | The folder to put it in. What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. Or leave it out and give drive_id and item_id of the folder. |
| `item_id` | string | no | at most 200 characters |  |
| `name` | string | no | at most 255 characters | The new file's name. Default: the uploaded file's own name. |

**Reply 200**: Success

[`Item`](#item).

### GET /api/sp/xlsx

Read an Excel workbook

The cells of one sheet of a .xlsx: values as a grid (text, numbers, true/false, dates as ISO text, errors), every formula by its cell (shared formulas written out), notes, and merged ranges; or as a Markdown table. detail=sheets lists the workbook's sheets (used range, hidden or not, Excel tables with their columns, a change hash), named ranges and properties without reading any cells. Values are the ones Excel saved: formulas are not recalculated, and number formats other than dates are not applied. Read in place with HTTP range requests: only the workbook's small parts, its shared text and the sheet asked for, which is left as soon as the range is read. A .xls or .xlsb cannot be read here: sp_render draws it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sp_read_xlsx`](mcp.md#sp_read_xlsx) |
| Errors | 400, 401, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `target` | query | string | no | at most 4000 characters | What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link. This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave target out and give drive_id and item_id. |
| `drive_id` | query | string | no | at most 200 characters | With item_id, instead of target: from sp_list_items or sp_get_item. |
| `item_id` | query | string | no | at most 200 characters |  |
| `account` | query | string | no | at most 40 characters | The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account. |
| `detail` | query | string | no | one of `values`, `markdown`, `sheets`; default `values` | values (the default): one sheet's cells as a grid, with formulas, comments and merged ranges. markdown: the same cells as a Markdown table headed by column letters and row numbers. sheets: only the workbook's sheets (used range, tables, hash), named ranges and properties: small, and the way to find what to read. |
| `sheet` | query | string | no | at most 200 characters | The sheet to read, by name (case ignored) or by place from 1. Default: the first visible worksheet. |
| `range` | query | string | no | at most 40 characters | The cells to read: A1:F50, a cell (B7), whole columns (B:D), whole rows (5:20) or to the sheet's end (A30:H). Default: the whole sheet, up to max_cells. |
| `max_cells` | query | integer | no | 1 to 50000; default `5000` | The most cells with something in them to return, 1 to 50000; default 5000. A range with no end stops at the first row past it, with truncated and next_range; a closed range holding more is refused. |
| `if_none_match` | query | string | no | at most 400 characters | A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  |  |
| `cell_count` | integer | no |  | Cells with something in them returned. |
| `comments` | map of [`XlsxComment`](#xlsxcomment) | no |  | Notes on the cells returned, by cell. |
| `ctag` | string | yes |  | Changes whenever the content changes: pass it back as if_none_match. |
| `drive_id` | string | yes |  |  |
| `etag` | string | yes |  |  |
| `formulas` | map of string | no |  | With detail=values: each formula by its cell, such as {"C5": "=SUM(A1:A4)"}; shared formulas written out for every cell. |
| `item_id` | string | yes |  |  |
| `markdown` | string | no |  |  |
| `merged` | array of string | no |  | Merged ranges touching the cells returned, such as A1:C1. Only when the sheet was read to its end: left out when truncated or when a range ended early. |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `names` | array of [`XlsxName`](#xlsxname) | no |  |  |
| `next_range` | string | no |  | When truncated: the range to ask for next. |
| `properties` | [`XlsxProperties`](#xlsxproperties) | no |  |  |
| `range` | string | no |  | The cells returned: from the range's start to its last cell with something in it. Empty when there was nothing. |
| `rows` | array of array of any or null | no |  | With detail=values: a list per row of range, a value per column: text, a number, true or false, an ISO date or time for a number in a date format, an error such as #DIV/0!, or null for an empty cell. Values as Excel last saved them. |
| `sheet` | string | no |  | The sheet read. |
| `sheet_number` | integer | no |  |  |
| `sheets` | array of [`XlsxSheet`](#xlsxsheet) | no |  |  |
| `size` | integer | yes |  | Bytes. |
| `truncated` | boolean | no |  | True when max_cells stopped the read: ask for next_range next. |
| `unchanged` | boolean | no |  | True when if_none_match was the current ctag; then nothing is read or sent. |
| `web_url` | string | yes |  |  |

## Admin

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/mirrors`](#get-apiadminmirrors) | Mirrors between accounts | browser session or API key, admins |
| POST | [`/api/admin/mirrors`](#post-apiadminmirrors) | Mirror one account's data into another | browser session or API key, admins |
| POST | [`/api/admin/mirrors/{mirror_id}/delete`](#post-apiadminmirrorsmirror_iddelete) | End a mirror | browser session or API key, admins |
| POST | [`/api/admin/mirrors/{mirror_id}/sync`](#post-apiadminmirrorsmirror_idsync) | Bring a mirror up to date now | browser session or API key, admins |
| GET | [`/api/admin/theme-defaults`](#get-apiadmintheme-defaults) | Default themes | browser session or API key, admins |
| POST | [`/api/admin/theme-defaults`](#post-apiadmintheme-defaults) | Replace the default themes | browser session or API key, admins |
| GET | [`/api/admin/users`](#get-apiadminusers) | List users | browser session or API key, admins |
| POST | [`/api/admin/users`](#post-apiadminusers) | Create an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/cancel-login-link`](#post-apiadminusersuser_idcancel-login-link) | Stop an account's login link working | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/copy-from`](#post-apiadminusersuser_idcopy-from) | Copy another account's data into this one | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/delete`](#post-apiadminusersuser_iddelete) | Delete an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/disabled`](#post-apiadminusersuser_iddisabled) | Disable or enable a user | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/expiry`](#post-apiadminusersuser_idexpiry) | Set when an account expires | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/export`](#post-apiadminusersuser_idexport) | Export an account's data to move it | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/import`](#post-apiadminusersuser_idimport) | Import an account's data from another instance | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/reissue-login`](#post-apiadminusersuser_idreissue-login) | A new login link for an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/rename`](#post-apiadminusersuser_idrename) | Rename someone | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/reset-two-factor`](#post-apiadminusersuser_idreset-two-factor) | Turn off an account's two-factor | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/revoke-access`](#post-apiadminusersuser_idrevoke-access) | Revoke a user's access | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/role`](#post-apiadminusersuser_idrole) | Change an account's role | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/sessions`](#get-apiadminusersuser_idsessions) | An account's signed-in devices | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/sessions/{session_id}/revoke`](#post-apiadminusersuser_idsessionssession_idrevoke) | Sign out one of an account's devices | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/sp-writes-off`](#post-apiadminusersuser_idsp-writes-off) | Switch off someone's SharePoint writes | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/theme`](#post-apiadminusersuser_idtheme) | Give an account a theme | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/view-links`](#get-apiadminusersuser_idview-links) | An account's view links | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/view-links`](#post-apiadminusersuser_idview-links) | Make a view link to an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/view-links/{link_id}/revoke`](#post-apiadminusersuser_idview-linkslink_idrevoke) | Stop an account's view link | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/cancel-login-link`](#post-apibulkadminuserscancel-login-link) | Stop an account's login link working, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/delete`](#post-apibulkadminusersdelete) | Delete an account, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/disabled`](#post-apibulkadminusersdisabled) | Disable or enable a user, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/reset-two-factor`](#post-apibulkadminusersreset-two-factor) | Turn off an account's two-factor, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/revoke-access`](#post-apibulkadminusersrevoke-access) | Revoke a user's access, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/role`](#post-apibulkadminusersrole) | Change an account's role, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/sessions/revoke`](#post-apibulkadminuserssessionsrevoke) | Sign out one of an account's devices, for many at once | browser session or API key, admins |

### GET /api/admin/mirrors

Mirrors between accounts

Every mirror, or with user_id only those that account is on, with each one's last sync, its report and any error.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_mirrors`](mcp.md#admin_list_mirrors) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | query | integer | no | at least 0 | Only the mirrors this account is on, either side. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirrors` | array of [`Mirror`](#mirror) | yes |  |  |

### POST /api/admin/mirrors

Mirror one account's data into another

Copies what from_user_id makes in the app to to_user_id, and keeps the copies current: new records, changes and deletes follow within about a minute. two_way mirrors to_user_id's back as well; when a record changed on both sides, the later change wins. Records that arrived through a mirror are never mirrored onward. The parts are copy-from's (themes and shortcuts are not mirrored); the refusals are copy-from's, plus 409 when the two accounts already have a mirror. The first sync runs now, and the reply carries its report.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_mirror`](mcp.md#admin_create_mirror) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `from_user_id` | integer | yes | at least 1 | The account whose data is mirrored. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the other account already has: suffix (the default) copies it with " (from <name>)" added; skip leaves it out. merge is suffix here. |
| `to_user_id` | integer | yes | at least 1 | The account that receives the copies. |
| `two_way` | boolean | no |  | Mirror to_user_id's data back to from_user_id too. When a record changed on both sides, the later change wins. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror` | [`Mirror`](#mirror) or null | yes |  |  |

### POST /api/admin/mirrors/{mirror_id}/delete

End a mirror

The mirror stops. Its copies stay, as ordinary records of the account they are in, unless remove_copies is true.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_mirror`](mcp.md#admin_delete_mirror) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `mirror_id` | path | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `remove_copies` | boolean | no |  | Delete the copies the mirror made too. Without it they stay, as ordinary records of the account they are in. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Copies deleted (remove_copies). |

### POST /api/admin/mirrors/{mirror_id}/sync

Bring a mirror up to date now

Runs the mirror's sync now and answers with it; the sync also runs on its own every 30 seconds or so.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_sync_mirror`](mcp.md#admin_sync_mirror) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `mirror_id` | path | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror` | [`Mirror`](#mirror) or null | yes |  |  |

### GET /api/admin/theme-defaults

Default themes

The theme list everyone without their own list sees. themes is null while the built-in ones apply.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_get_theme_defaults`](mcp.md#admin_get_theme_defaults) |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes` | array of [`Theme`](#theme) or null | yes |  | null while the built-in themes apply. |

### POST /api/admin/theme-defaults

Replace the default themes

Replace the theme list everyone without their own list sees, 1 to 40 themes in the Theme schema of the API reference. null puts the built-in themes back.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_theme_defaults`](mcp.md#admin_set_theme_defaults) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `themes` | array of [`Theme`](#theme) or null | no |  | 1 to 40 themes. null goes back to the built-in ones. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `ok` | boolean | yes |  |  |
| `themes` | array of [`Theme`](#theme) or null | yes |  |  |

### GET /api/admin/users

List users

Accounts, a page at a time, including disabled ones, with each one's role and which is the owner. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_users`](mcp.md#admin_list_users) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep accounts whose name or username contains this, in any case. |
| `sort` | query | string | no | one of `display_name`, `role`, `disabled`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `users` | array of [`User`](#user) | yes |  |  |

### POST /api/admin/users

Create an account

Make a new account and its first login link, to hand to the person. role is admin, user or viewer (reads only). account_expires_at, when given, is when the account stops working. Answers with user_id and the link.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_user`](mcp.md#admin_create_user) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account_expires_at` | string (date-time) or null | no |  | When the account stops working (RFC 3339). Left out: never. expires_in_minutes is the login link's expiry, not this. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters |  |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `kind` | string | no | one of `person`, `service`; default `person` | person, the default. service is refused (403 service_account): a service account is made by Connect on the owner's API keys screen. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `user_id` | integer | yes |  |  |

### POST /api/admin/users/{user_id}/cancel-login-link

Stop an account's login link working

Void an account's live login link without making a new one: a link that went somewhere it should not have.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_cancel_login_link`](mcp.md#admin_cancel_login_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Links removed: 0 or 1. |

### POST /api/admin/users/{user_id}/copy-from

Copy another account's data into this one

Copies what from_user_id made in the app (its themes and shortcuts, its files, and the app's own records) to user_id, as new records, in one step: all of it or none. Sessions, API keys, login and invite links, webhooks, the password, the PIN and two-factor are never copied. Themes and shortcuts are copied only to an account with none of its own. 409 when either account is the owner, an owner seat or a service account; the owner rule applies to both accounts. dry_run says what would be copied and writes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_copy_user_data`](mcp.md#admin_copy_user_data) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `dry_run` | boolean | no |  | Say what would be copied, and write nothing. |
| `from_user_id` | integer | yes | at least 1 | The account whose data is copied. user_id, in the path, receives the copy. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the target already has: suffix (the default) copies it with " (from <source's name>)" added; merge puts its items into the target's record of that name where the part supports it, and is suffix elsewhere; skip leaves it out. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | yes |  |  |
| `not_copied` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record this app never copies, and why: records shared between people. |
| `parts` | array of [`UserDataPart`](#userdatapart) | yes |  | What each part copied, in the order the app registered them. |

### POST /api/admin/users/{user_id}/delete

Delete an account

Remove an account for good, with its sessions, login link and API keys.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_user`](mcp.md#admin_delete_user) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | [`Revoked`](#revoked) | yes |  |  |

### POST /api/admin/users/{user_id}/disabled

Disable or enable a user

Switch an account off (disabled: true) or back on (false). Disabling signs it out everywhere and voids its live login link; its API keys stop working while it is off. Reversible. The owner and your own account cannot be disabled.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_disabled`](mcp.md#admin_set_user_disabled) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `disabled` | boolean | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/expiry

Set when an account expires

expires_at is when the account stops working (RFC 3339), or null for never. Once it passes the account counts as disabled: sign-in, its sessions and its keys stop, and housekeeping disables it and revokes its access. A later expiry does not re-enable an account housekeeping already disabled. It must be in the future. The owner's account never expires, nobody sets their own, and only the owner sets an admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_expiry`](mcp.md#admin_set_user_expiry) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_at` | string (date-time) or null | yes |  | When the account stops working (RFC 3339), or null for never. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/export

Export an account's data to move it

Everything the account made in the app (its themes and shortcuts, its files, and the app's own records), as one bundle for POST /api/admin/users/{user_id}/import on another instance of this app. Read from one snapshot and streamed as it is made. Sessions, API keys, login, invite and view links, webhooks, mirrors, the password, the PIN and two-factor never leave. Nothing changes here: moving is export, import, then deleting this account. The bundle holds the account's data in the clear, so whoever relays it keeps it no longer than the import takes. 409 for the owner, an owner seat or a service account; the owner rule applies.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: a transfer bundle is a binary stream |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: The bundle: a gzip'd tar of manifest.json, files/<file id> and parts/<part>.jsonl

Raw bytes, as `application/x-transfer+gzip`.

### POST /api/admin/users/{user_id}/import

Import an account's data from another instance

The body is a bundle from POST /api/admin/users/{user_id}/export on another instance of this app, sent as it came; it is exempt from server.body_limit_bytes and capped at transfer.max_bytes, as sent and as unpacked (413 too_large). Every record arrives as a new one of user_id's, with a new id, in one step: all of it or none. Themes and shortcuts arrive only in an account with none of its own. 400 bad_bundle for a bundle that is not well formed; 409 format_unsupported, app_mismatch or unknown_part for one this app cannot read; 413 instance_quota when the files would pass the instance's storage. 409 for the owner, an owner seat or a service account; the owner rule applies. dry_run=true reads it all and writes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: a transfer bundle is a binary stream |
| Errors | 400, 401, 403, 404, 409, 413, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `on_name_clash` | query | string | no |  | A record whose name the account already has: suffix (the default) imports it with " (from <exported account's name>)" added; merge puts its items into the account's record of that name where the part supports it, and is suffix elsewhere; skip leaves it out. |
| `dry_run` | query | string | no |  | true reads the whole bundle and says what would be imported, and writes nothing; false (the default) imports it. |
| `X-CSRF-Token` | header | string | no |  | From GET /api/me. Browser sessions only. |

**Request body**

Raw bytes, as `application/x-transfer+gzip`.

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | yes |  |  |
| `not_transferred` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record that did not move, and why: shared between people, or not transferable yet. |
| `parts` | array of [`TransferPart`](#transferpart) | yes |  | What each part imported, in the order the app registered them. |

### POST /api/admin/users/{user_id}/reissue-login

A new login link for an account

For someone who lost their device or their link: a fresh login link for their account.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reissue_login`](mcp.md#admin_reissue_login) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/rename

Rename someone

Change another account's display name (1-80 characters). Only the owner, or an instance admin, renames an admin. expect, when given, is the name you think it has now; if it changed meanwhile the rename is refused with the current name.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_rename_user`](mcp.md#admin_rename_user) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters | 1-80 characters. |
| `expect` | string or null | no |  | The name you think they have. Answers 409 if it is another. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/reset-two-factor

Turn off an account's two-factor

For someone who lost both their phone and their recovery codes: switches their two-factor sign-in off so a login link lets them in again. Only the owner resets an admin's; the owner's is reset from a shell.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reset_two_factor`](mcp.md#admin_reset_two_factor) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/revoke-access

Revoke a user's access

For an account that may be compromised: ends every session and voids its live login link and every API key it holds, at once.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_access`](mcp.md#admin_revoke_access) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `revoked` | [`Revoked`](#revoked) | yes |  |  |

### POST /api/admin/users/{user_id}/role

Change an account's role

Make an account an admin, an ordinary user, or a viewer, who may read but change nothing. Only the owner takes an admin's rights away; the owner is always an admin, and nobody changes their own role. Becoming an admin ends the account's sessions and live login link. Inside an instance, only the owner makes or unmakes an instance_admin, and an instance_admin may take an admin's rights away.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_role`](mcp.md#admin_set_user_role) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `role` | string | yes |  |  |

### GET /api/admin/users/{user_id}/sessions

An account's signed-in devices

Where an account is signed in: every session, with when it started and was last seen. Addresses are shown to the owner and service accounts only. Nobody sees the owner's, and only the owner sees another admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_user_sessions`](mcp.md#admin_list_user_sessions) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `sessions` | array of [`Session`](#session) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/admin/users/{user_id}/sessions/{session_id}/revoke

Sign out one of an account's devices

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_user_session`](mcp.md#admin_revoke_user_session) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/sp-writes-off

Switch off someone's SharePoint writes

Make an account read-only for SharePoint. Only its owner turns it back on, from their own Account screen. Only the owner does this to another admin.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: An admin's switch over another account, kept out of MCP: a client acts on its own account's files, not on who else may write. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/theme

Give an account a theme

Put one theme (the Theme schema) on another account and make it the one it uses. It starts from the list the account sees now (its own, else the defaults, else the built-in ones), replaces the theme with the same id or adds it at the end (at most 40), and saves that as the account's own list. Only the owner does this to an admin, and nobody to the owner.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_theme`](mcp.md#admin_set_user_theme) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme` | [`Theme`](#theme) | yes |  | The theme to put on the account and make its pick, in the Theme schema. One with the same id replaces it. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  | The theme the account now uses. |

### GET /api/admin/users/{user_id}/view-links

An account's view links

The account's view links, newest first, with what each allows and whether it still opens the account. Revoked and expired ones stay listed for 30 days.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_view_links`](mcp.md#admin_list_view_links) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `links` | array of [`ViewLink`](#viewlink) | yes |  | Newest first, revoked and expired ones included for 30 days. |

### POST /api/admin/users/{user_id}/view-links

Make a view link to an account

A link that shows the account to whoever opens it, read-only, with no sign-in: what the person sees, minus their sign-in settings. It lasts 7 days and any number of visits unless you say otherwise. The owner rule applies; an owner seat and a service account have none. The path is shown only now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_view_link`](mcp.md#admin_create_view_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | no |  | Open the view as soon as the link is visited, without the visitor pressing Open view. Needs max_uses 0 (unlimited). Default false. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default 10080 (7 days). |
| `label` | string | no | at most 80 characters | What the link is for, shown in the list of links. At most 80 characters. |
| `max_uses` | integer or null | no | 0 to 1000 | Visits the link allows: 1-1000, or 0 (the default) for unlimited. |
| `show_banner` | boolean | no |  | Show the visitor a banner saying whose account this is, read-only, with a Stop viewing button. Default false: the view is read-only either way, with nothing saying so. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link` | [`ViewLink`](#viewlink) | yes |  |  |
| `view_path` | string | yes |  | Path of the view link. Anyone holding it sees the account read-only: treat it like a password. Shown only now. |

### POST /api/admin/users/{user_id}/view-links/{link_id}/revoke

Stop an account's view link

The link stops working, and every view it has open ends. The owner rule applies.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_view_link`](mcp.md#admin_revoke_view_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `link_id` | path | string | yes | 1 to 64 characters | The link's id, from the list of the account's view links. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ended` | integer | yes |  | Views it had open, now ended. |
| `link` | [`ViewLink`](#viewlink) | yes |  |  |

### POST /api/bulk/admin/users/cancel-login-link

Stop an account's login link working, for many at once

Runs POST /api/admin/users/{user_id}/cancel-login-link once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_cancel_login_link_bulk`](mcp.md#admin_cancel_login_link_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/delete

Delete an account, for many at once

Runs POST /api/admin/users/{user_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_user_bulk`](mcp.md#admin_delete_user_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/disabled

Disable or enable a user, for many at once

Runs POST /api/admin/users/{user_id}/disabled once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_disabled_bulk`](mcp.md#admin_set_user_disabled_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].disabled` | boolean | no |  |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.disabled` | boolean | no |  |  |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/reset-two-factor

Turn off an account's two-factor, for many at once

Runs POST /api/admin/users/{user_id}/reset-two-factor once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reset_two_factor_bulk`](mcp.md#admin_reset_two_factor_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/revoke-access

Revoke a user's access, for many at once

Runs POST /api/admin/users/{user_id}/revoke-access once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_access_bulk`](mcp.md#admin_revoke_access_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/role

Change an account's role, for many at once

Runs POST /api/admin/users/{user_id}/role once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_role_bulk`](mcp.md#admin_set_user_role_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/sessions/revoke

Sign out one of an account's devices, for many at once

Runs POST /api/admin/users/{user_id}/sessions/{session_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_user_session_bulk`](mcp.md#admin_revoke_user_session_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

## Invite links

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/invite-links`](#get-apiadmininvite-links) | List invite links | browser session or API key, admins |
| POST | [`/api/admin/invite-links`](#post-apiadmininvite-links) | Create an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/delete`](#post-apiadmininvite-linkslink_iddelete) | Delete an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/limits`](#post-apiadmininvite-linkslink_idlimits) | Change an invite link's places and expiry | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/rename`](#post-apiadmininvite-linkslink_idrename) | Rename an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/restore`](#post-apiadmininvite-linkslink_idrestore) | Undo deleting an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/revoke`](#post-apiadmininvite-linkslink_idrevoke) | Switch off an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/switch-on`](#post-apiadmininvite-linkslink_idswitch-on) | Switch an invite link back on | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/delete`](#post-apibulkadmininvite-linksdelete) | Delete an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/restore`](#post-apibulkadmininvite-linksrestore) | Undo deleting an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/revoke`](#post-apibulkadmininvite-linksrevoke) | Switch off an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/switch-on`](#post-apibulkadmininvite-linksswitch-on) | Switch an invite link back on, for many at once | browser session or API key, admins |
| POST | [`/api/join/claim`](#post-apijoinclaim) | Sign in as an existing account | anyone |
| POST | [`/api/join/create`](#post-apijoincreate) | Join as a new account | anyone |
| POST | [`/api/join/info`](#post-apijoininfo) | What an invite link is | anyone |
| POST | [`/api/join/match`](#post-apijoinmatch) | Accounts matching a name | anyone |

### GET /api/admin/invite-links

List invite links

Group invite links, a page at a time: label, places used and left, expiry, and whether each still works. The links themselves are never shown again after creation. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_invite_links`](mcp.md#admin_list_invite_links) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep links whose label or maker contains this, in any case. |
| `sort` | query | string | no | one of `label`, `used`, `expires_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `invite_links` | array of [`InviteLink`](#invitelink) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/invite-links

Create an invite link

One link for a group: each person who opens it joins as a new account with role (user, the default, or viewer), up to max_uses people, for days days.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_invite_link`](mcp.md#admin_create_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer | yes | 1 to 365 |  |
| `label` | string | yes | 1 to 80 characters |  |
| `max_uses` | integer | yes | 1 to 1000 |  |
| `role` | string | no | one of `user`, `viewer`; default `user` | The role each person who joins gets: user, or viewer (reads only). |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_by` | integer | yes |  |  |
| `created_by_name` | string | no |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `join_path` | string | yes |  | The link to hand out, shown in this response only. A credential: treat it like a password. |
| `label` | string | yes |  |  |
| `live` | boolean | yes |  |  |
| `max_uses` | integer | yes |  |  |
| `remaining` | integer | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `role` | string | yes | one of `user`, `viewer` | The role each person who joins gets. |
| `used` | integer | yes |  |  |

### POST /api/admin/invite-links/{link_id}/delete

Delete an invite link

Take an invite link off the list and stop it working. The accounts it made stay.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_invite_link`](mcp.md#admin_delete_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/limits

Change an invite link's places and expiry

Set how many people the link may take in (never fewer than have joined) and, when days is given, a new expiry counted from now. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_invite_link_limits`](mcp.md#admin_set_invite_link_limits) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer or null | no | 1 to 365 | Counted from now. Leave out to keep the expiry. |
| `max_uses` | integer | yes | 1 to 1000 | Not fewer than have joined. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/admin/invite-links/{link_id}/rename

Rename an invite link

Change the label people see on an invite link's join page (1-80 characters). expect, when given, is the label you think it has now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_rename_invite_link`](mcp.md#admin_rename_invite_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The label you think it has. Answers 409 if it has another. |
| `label` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/restore

Undo deleting an invite link

Bring back an invite link deleted in the last few minutes, working as before. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_restore_invite_link`](mcp.md#admin_restore_invite_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/admin/invite-links/{link_id}/revoke

Switch off an invite link

Stop an invite link from letting anyone else join or sign in through it. Accounts it already made keep working. Cannot be switched back on.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_invite_link`](mcp.md#admin_revoke_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/switch-on

Switch an invite link back on

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_switch_on_invite_link`](mcp.md#admin_switch_on_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/bulk/admin/invite-links/delete

Delete an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_invite_link_bulk`](mcp.md#admin_delete_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/restore

Undo deleting an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_restore_invite_link_bulk`](mcp.md#admin_restore_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/revoke

Switch off an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_invite_link_bulk`](mcp.md#admin_revoke_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/switch-on

Switch an invite link back on, for many at once

Runs POST /api/admin/invite-links/{link_id}/switch-on once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_switch_on_invite_link_bulk`](mcp.md#admin_switch_on_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/join/claim

Sign in as an existing account

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

[`Joined`](#joined).

### POST /api/join/create

Join as a new account

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 201**: Success

[`Joined`](#joined).

### POST /api/join/info

What an invite link is

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `remaining` | integer | yes |  |  |

### POST /api/join/match

Accounts matching a name

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `can_create` | boolean | yes |  |  |
| `matches` | array of object | yes |  |  |
| `matches[].display_name` | string | yes |  |  |
| `matches[].has_pin` | boolean | yes |  |  |
| `matches[].id` | integer | yes |  |  |

## Owner

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/jobs`](#get-apiownerjobs) | Background jobs | browser session only, the owner |
| POST | [`/api/owner/jobs/{name}/run`](#post-apiownerjobsnamerun) | Run a job now | browser session only, the owner |
| GET | [`/api/owner/logs/days`](#get-apiownerlogsdays) | The days on record | browser session only, instance admins and the owner |
| GET | [`/api/owner/logs/days/{date}`](#get-apiownerlogsdaysdate) | One day's entries | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/days/{date}/delete`](#post-apiownerlogsdaysdatedelete) | Delete one day | browser session only, the owner |
| GET | [`/api/owner/logs/days/{date}/download`](#get-apiownerlogsdaysdatedownload) | One day's entries as a file | browser session only, instance admins and the owner |
| GET | [`/api/owner/logs/ip-names`](#get-apiownerlogsip-names) | What the owner calls addresses | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/ip-names`](#post-apiownerlogsip-names) | Name an address or a range, or rename one | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/ip-names/delete`](#post-apiownerlogsip-namesdelete) | Take a name off an address or a range | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/prune`](#post-apiownerlogsprune) | Apply the retention rules now | browser session only, the owner |
| GET | [`/api/owner/logs/stream`](#get-apiownerlogsstream) | New log entries as they happen | browser session only, instance admins and the owner |
| GET | [`/api/owner/portal`](#get-apiownerportal) | ProjectPortal's accounts | browser session only, the owner |
| POST | [`/api/owner/portal/connect`](#post-apiownerportalconnect) | Connect ProjectPortal | browser session only, the owner |
| POST | [`/api/owner/portal/disconnect`](#post-apiownerportaldisconnect) | Disconnect ProjectPortal | browser session only, the owner |
| POST | [`/api/owner/portal/owner-sign-in`](#post-apiownerportalowner-sign-in) | Let ProjectPortal sign you in | browser session only, the owner |
| GET | [`/api/owner/settings`](#get-apiownersettings) | config.yaml, as a form | browser session only, the owner |
| POST | [`/api/owner/settings`](#post-apiownersettings) | Save settings | browser session only, the owner |
| POST | [`/api/owner/users/{user_id}/password-access`](#post-apiownerusersuser_idpassword-access) | Allow or block an account's password | browser session only, instance admins and the owner |
| POST | [`/api/portal/owner-login-link`](#post-apiportalowner-login-link) | A login link for the owner, for ProjectPortal | API key only, admins |

### GET /api/owner/jobs

Background jobs

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `jobs` | array of [`Job`](#job) | yes |  |  |

### POST /api/owner/jobs/{name}/run

Run a job now

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes |  | The job's name, from GET /api/owner/jobs. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/logs/days

The days on record

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no |  | The Logs screen's search. |

**Reply 200**: Success

[`LogDays`](#logdays).

### GET /api/owner/logs/days/{date}

One day's entries

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |
| `q` | query | string | no |  | The Logs screen's search. |
| `before` | query | integer or null | no | at least 0 |  |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |

**Reply 200**: Success

[`LogDay`](#logday).

### POST /api/owner/logs/days/{date}/delete

Delete one day

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deleted` | boolean | yes |  |  |

### GET /api/owner/logs/days/{date}/download

One day's entries as a file

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |

**Reply 200**: Success

Text, as `application/x-ndjson`.

### GET /api/owner/logs/ip-names

What the owner calls addresses

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 403, 404, 429, 503 |

**Reply 200**: Success

[`IPNames`](#ipnames).

### POST /api/owner/logs/ip-names

Name an address or a range, or rename one

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters |  |
| `target` | string | yes | e.g. `10.0.0.0/24` | An address, or a range such as 10.0.0.0/24. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `target` | string | yes |  |  |

### POST /api/owner/logs/ip-names/delete

Take a name off an address or a range

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `target` | string | yes | e.g. `10.0.0.0/24` | An address, or a range such as 10.0.0.0/24. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deleted` | boolean | yes |  |  |

### POST /api/owner/logs/prune

Apply the retention rules now

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`PruneResult`](#pruneresult).

### GET /api/owner/logs/stream

New log entries as they happen

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no |  | The Logs screen's search. |

**Reply 200**: Success

Text, as `text/event-stream`.

### GET /api/owner/portal

ProjectPortal's accounts

The service accounts ProjectPortal works through, each with its live keys and when they expire.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | array of [`PortalAccount`](#portalaccount) | yes |  | Every service account, oldest first. |

### POST /api/owner/portal/connect

Connect ProjectPortal

Makes the service account named name (ProjectPortal when left out) if there is none, and one admin key for it, lasting days (1-365), that may make keys for other accounts and never makes sign-in links for other admins. owner_sign_in true also lets it sign you, the owner, in. Answers with the key and its credential, shown only now: paste it into ProjectPortal as this app's admin key.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer | yes | 1 to 365 | How long the key lasts, in days. |
| `name` | string | no | 1 to 80 characters; default `ProjectPortal` | The service account's name. Left out: ProjectPortal. |
| `owner_sign_in` | boolean or null | no |  | true lets the account sign you, the owner, in (owner_sign_in); false stops it. Left out: unchanged. |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/owner/portal/disconnect

Disconnect ProjectPortal

Revokes every key of the service account user_id, and with them every key and link those keys made. The account stays, with no way in, until Connect gives it a key again.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `user_id` | integer | yes |  | The service account. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `revoked` | integer | yes |  | Its keys revoked. The keys and links they made went with them. |

### POST /api/owner/portal/owner-sign-in

Let ProjectPortal sign you in

on true lets the service account user_id make one-time, 15-minute login links for you, the owner, so Join and Open in ProjectPortal sign you in as yourself. on false stops it. Links it already made still work until used or expired; Disconnect voids them.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true lets it make one-time login links for you; false stops it. |
| `user_id` | integer | yes | at least 1 | The service account. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/settings

config.yaml, as a form

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

[`SettingsSnapshot`](#settingssnapshot).

### POST /api/owner/settings

Save settings

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `changes` | object | yes |  | Setting paths and their new values. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `version` | string | yes |  |  |

**Reply 200**: Success

[`SettingsResult`](#settingsresult).

### POST /api/owner/users/{user_id}/password-access

Allow or block an account's password

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `allowed` | boolean | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `password_blocked` | boolean | yes |  |  |

### POST /api/portal/owner-login-link

A login link for the owner, for ProjectPortal

Only a service account's key, and only once the owner switched on "Sign me in from ProjectPortal" for that account (403 otherwise). Answers a login link for the owner that works once, for 15 minutes, and user_id, the owner's id here. Two-factor sign-in still asks for a code.

|  |  |
|---|---|
| Who may call | API key only, admins |
| MCP tool | None, HTTP only: ProjectPortal's own call: a way in as the owner is never an agent's tool. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `user_id` | integer | yes |  | The owner's account id here. |

## Webhooks

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/webhooks`](#get-apiownerwebhooks) | Webhooks | browser session only, the owner |
| POST | [`/api/owner/webhooks`](#post-apiownerwebhooks) | Create a webhook | browser session only, the owner |
| GET | [`/api/owner/webhooks/events`](#get-apiownerwebhooksevents) | Events a webhook can ask for | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/delete`](#post-apiownerwebhookswebhook_iddelete) | Delete a webhook | browser session only, the owner |
| GET | [`/api/owner/webhooks/{webhook_id}/deliveries`](#get-apiownerwebhookswebhook_iddeliveries) | Recent deliveries | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/deliveries/{delivery_id}/resend`](#post-apiownerwebhookswebhook_iddeliveriesdelivery_idresend) | Send a failed delivery again | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/enabled`](#post-apiownerwebhookswebhook_idenabled) | Switch a webhook on or off | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/rename`](#post-apiownerwebhookswebhook_idrename) | Rename a webhook | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/restore`](#post-apiownerwebhookswebhook_idrestore) | Undo deleting a webhook | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/rotate-secret`](#post-apiownerwebhookswebhook_idrotate-secret) | Replace a webhook's signing secret | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/target`](#post-apiownerwebhookswebhook_idtarget) | Change a webhook's address and events | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/test`](#post-apiownerwebhookswebhook_idtest) | Send a test event | browser session only, the owner |

### GET /api/owner/webhooks

Webhooks

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep webhooks whose name or address contains this, in any case. |
| `sort` | query | string | no | one of `name`, `url`, `enabled` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `webhooks` | array of [`Webhook`](#webhook) | yes |  |  |

### POST /api/owner/webhooks

Create a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of string | yes |  |  |
| `name` | string | yes | 1 to 80 characters |  |
| `url` | string | yes | 1 to 2000 characters |  |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `enabled` | boolean | yes |  |  |
| `events` | array of string | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `secret` | string | yes |  | Shown in this response only. |
| `url` | string | yes |  |  |

### GET /api/owner/webhooks/events

Events a webhook can ask for

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `events` | array of string | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/delete

Delete a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/webhooks/{webhook_id}/deliveries

Recent deliveries

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deliveries` | array of [`WebhookDelivery`](#webhookdelivery) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/deliveries/{delivery_id}/resend

Send a failed delivery again

A new delivery with the same body. The failed one stays listed.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |
| `delivery_id` | path | string | yes |  | The delivery's id, from GET /api/owner/webhooks/{webhook_id}/deliveries. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/enabled

Switch a webhook on or off

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `enabled` | boolean | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/rename

Rename a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/restore

Undo deleting a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`Webhook`](#webhook).

### POST /api/owner/webhooks/{webhook_id}/rotate-secret

Replace a webhook's signing secret

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `secret` | string | yes |  | Shown only here. The old one has stopped working. |

### POST /api/owner/webhooks/{webhook_id}/target

Change a webhook's address and events

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of string | yes |  |  |
| `expect` | object or null | no |  | What you think it has now. Answers 409 if it has something else. |
| `expect.events` | array of string | yes |  |  |
| `expect.url` | string | yes |  |  |
| `url` | string | yes | 1 to 2000 characters | Checked like a new webhook's. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/test

Send a test event

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## Monitoring

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/api.json`](#get-apiapijson) | This document | browser session or API key, anyone signed in |
| GET | [`/api/api.md`](#get-apiapimd) | The API reference as Markdown tables for people | browser session or API key, anyone signed in |
| GET | [`/api/health`](#get-apihealth) | Is the process up | anyone |
| GET | [`/api/mcp.json`](#get-apimcpjson) | The MCP tools: every tool /mcp has, its arguments, and the route it stands for | browser session or API key, anyone signed in |
| GET | [`/api/mcp.md`](#get-apimcpmd) | The MCP tools as Markdown tables for people | browser session or API key, anyone signed in |
| GET | [`/api/ready`](#get-apiready) | Can the server do real work | anyone |
| GET | [`/mcp`](#get-mcp) | Refused: this server has no stream | anyone |
| POST | [`/mcp`](#post-mcp) | Model Context Protocol, at the key's role | API key only, anyone signed in |
| DELETE | [`/mcp`](#delete-mcp) | Refused: this server keeps no sessions | anyone |
| GET | [`/metrics`](#get-metrics) | Prometheus metrics | API key only, admins |

### GET /api/api.json

This document

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The API reference itself; GET /api/mcp.json is the MCP one. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

An empty object.

### GET /api/api.md

The API reference as Markdown tables for people

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The API reference itself, for people; GET /api/api.json is the same as JSON. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/markdown`.

### GET /api/health

Is the process up

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/mcp.json

The MCP tools: every tool /mcp has, its arguments, and the route it stands for

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The MCP reference itself; tools/list gives the same list. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

An empty object.

### GET /api/mcp.md

The MCP tools as Markdown tables for people

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The MCP reference itself, for people; tools/list gives the same list. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/markdown`.

### GET /api/ready

Can the server do real work

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /mcp

Refused: this server has no stream

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 404, 429, 503 |

**Reply 405**: Success

### POST /mcp

Model Context Protocol, at the key's role

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: The MCP endpoint itself. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

An empty object.

**Reply 200**: Success

An empty object.

### DELETE /mcp

Refused: this server keeps no sessions

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 404, 429, 503 |

**Reply 405**: Success

### GET /metrics

Prometheus metrics

|  |  |
|---|---|
| Who may call | API key only, admins |
| MCP tool | None, HTTP only: Scraped by Prometheus over HTTP. |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/plain`.

## Instances

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/owner/control`](#post-apiownercontrol) | Go back to the Instances screen | browser session only, the owner |
| GET | [`/api/owner/instances`](#get-apiownerinstances) | Every instance | browser session or API key, admins |
| POST | [`/api/owner/instances`](#post-apiownerinstances) | Create an instance | browser session or API key, admins |
| POST | [`/api/owner/instances/legacy-credentials/end`](#post-apiownerinstanceslegacy-credentialsend) | Stop credentials from before instances working | browser session only, the owner |
| GET | [`/api/owner/instances/{iid}/accounts`](#get-apiownerinstancesiidaccounts) | An instance's accounts | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/admins`](#post-apiownerinstancesiidadmins) | Appoint or remove an instance admin | browser session or API key, admins |
| POST | [`/api/owner/instances/{iid}/archive`](#post-apiownerinstancesiidarchive) | Archive an instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/auth-overrides`](#post-apiownerinstancesiidauth-overrides) | Tighten sign-in for one instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/enter`](#post-apiownerinstancesiidenter) | Go into an instance as its owner | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/export`](#post-apiownerinstancesiidexport) | Download one instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/limits`](#post-apiownerinstancesiidlimits) | Set an instance's limits | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/rename`](#post-apiownerinstancesiidrename) | Rename an instance | browser session or API key, admins |
| POST | [`/api/owner/instances/{iid}/restore`](#post-apiownerinstancesiidrestore) | Bring an archived instance back | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/users/{user_id}/move`](#post-apiownerinstancesiidusersuser_idmove) | Move an account to another instance | browser session or API key, admins |
| GET | [`/api/owner/storage`](#get-apiownerstorage) | The disk, and each instance's share | browser session only, the owner |

### POST /api/owner/control

Go back to the Instances screen

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### GET /api/owner/instances

Every instance

Every instance, for the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instances` | array of [`Instance`](#instance) | yes |  |  |
| `legacy_credentials` | boolean | yes |  | Links, keys and browsers from before instances still work in the instance they were moved into. |
| `legacy_instance` | string | no |  | The instance they work in. |
| `legacy_used_30d` | integer or null | no |  | How many of them were used in the last 30 days: sessions, keys and links, each counted once. Only while they still work. |

### POST /api/owner/instances

Create an instance

Makes an instance and its first instance admin, and answers that admin's one-use login link. For the owner's session in control, or a service account's admin key in control (ProjectPortal's); a key also gets portal_key, an admin key for a service account of the same name inside the new instance, lasting as long as the calling key.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `admin_name` | string | no | at most 80 characters | Name of its first instance admin. Defaults to Instance admin. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters | The instance's name. Only the owner sees it. |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `admin_user_id` | integer | yes |  |  |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `iid` | string | yes |  |  |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `portal_key` | [`NewAPIKey`](#newapikey) or null | no |  | Only when a control key made the instance: an admin key, shown only now, for a service account of the same name inside it. |
| `unlimited` | boolean | yes |  |  |

### POST /api/owner/instances/legacy-credentials/end

Stop credentials from before instances working

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/instances/{iid}/accounts

An instance's accounts

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `users` | array of [`User`](#user) | yes |  |  |

### POST /api/owner/instances/{iid}/admins

Appoint or remove an instance admin

Makes an account of an instance its instance admin (on: true), or an admin again (on: false). For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true makes the account an instance admin; false makes it an admin. |
| `user_id` | integer | yes | at least 1 |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/archive

Archive an instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/auth-overrides

Tighten sign-in for one instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `api_keys_off` | boolean | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `invite_links_off` | boolean | no |  |  |
| `passwords_off` | boolean | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/enter

Go into an instance as its owner

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/export

Download one instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `include_key` | boolean | no |  | Put the instance's own key in the file, so it opens without this container. Never secret.key. |

**Reply 200**: Success

Text, as `application/gzip`.

### POST /api/owner/instances/{iid}/limits

Set an instance's limits

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `max_accounts` | integer | yes | at least 0 | Accounts allowed. 0 uses the server's default. |
| `requests_per_minute` | integer | yes | at least 0 | Requests per minute. 0 uses the server's default. |
| `storage_bytes` | integer | yes | at least 0 | File bytes allowed. 0 uses the server's default. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/rename

Rename an instance

Renames an instance. For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/restore

Bring an archived instance back

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/users/{user_id}/move

Move an account to another instance

Moves one account of instance iid, with everything it made, into instance to_iid of this container, in one step: the export and import of an account's data, inside the server, with no size cap. Records get new ids, names clash by on_name_clash, files are sealed again under the target's keys. Without into_user_id the move creates the receiving account; unless keep_source, the source account is deleted once the move has committed. 404 for an instance or account that is not there; 400 when to_iid is iid; 503 instance_offline, 410 instance_purged or 409 for an archived instance; 409 owner_seat for an owner seat, 409 for a service account, 409 instance_full past the target's max_accounts, 409 for a username the target already has; 413 instance_quota past its storage. For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 409, 410, 413, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |
| `user_id` | path | integer | yes | at least 1 | The account to move, in instance iid. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `dry_run` | boolean | no |  | true runs the whole move and keeps nothing: nothing is created, imported or deleted. |
| `into_user_id` | integer | no |  | An account of to_iid to merge into. Left out, the move creates one with the source's display name, role, expiry and username. |
| `keep_source` | boolean | no |  | true leaves the source account where it is; by default it is deleted once the move has committed. |
| `on_name_clash` | string | no |  | A record whose name the receiving account already has: suffix (the default), merge or skip, as the import's. |
| `to_iid` | string | yes |  | The instance it moves to, another of this container's. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created` | boolean | yes |  | true when the move made the receiving account (or would have, on a dry run). |
| `dry_run` | boolean | yes |  |  |
| `not_transferred` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record that did not move, and why. |
| `parts` | array of [`TransferPart`](#transferpart) | yes |  | What each part imported, in the order the app registered them. |
| `source_deleted` | boolean | yes |  | false with keep_source, on a dry run, or when the delete after the move failed: then the account is in both instances until it is deleted. |
| `user_id` | integer | yes |  | The receiving account in to_iid; 0 on a dry run that would have created one. |

### GET /api/owner/storage

The disk, and each instance's share

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `disk_free_bytes` | integer | no |  | Left out where the system will not say. |
| `disk_total_bytes` | integer | no |  | Left out where the system will not say. |
| `instances` | array of object | yes |  |  |
| `instances[].bytes` | integer | yes |  | Everything in the instance's folder: database, files and log. |
| `instances[].iid` | string | yes |  |  |

## Schemas

The shapes the routes above refer to by name.

### APIKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `user_id` | integer | yes |  |  |

### AgentKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `api_doc_url` | string | no |  | The API reference as Markdown; read it with the same Authorization header. |
| `base_url` | string | yes |  | This server's address. Every route in the API reference is under it. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `credential` | string | yes |  | Shown in this response only, and never recoverable. |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoke_url` | string | yes |  | POST here with the new key, body {}, to revoke it when the job is done. |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `usage` | string | yes |  |  |
| `user_id` | integer | yes |  |  |

### BulkReply

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `done` | integer | yes |  | How many items worked. |
| `failed` | integer | yes |  | How many did not. |
| `results` | array of [`BulkResult`](#bulkresult) | yes |  | One per item, in the order they were sent. |

### BulkResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | no |  | When it failed: the route's words for why. |
| `index` | integer | yes |  | The item's place in items, from 0. |
| `ok` | boolean | yes |  |  |
| `reply` | object | no |  | When it worked: the route's own reply, if it has one. |
| `request_id` | string | no |  | On a 5xx: the reference that finds this failure in the log. |
| `status` | integer | no |  | When it failed: the status the route would have answered. |

### DocxBlock

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `align` | string | no |  | center or right, when not left or justified. |
| `comments` | array of integer | no |  | Ids of the comments on it, from comments. |
| `heading_level` | integer | no |  | 0 for a Title, 1 to 9 for a heading (its outline level). |
| `images` | array of [`DocxImage`](#docximage) | no |  |  |
| `list_id` | integer | no |  | Which list it belongs to: items with the same list_id count together. |
| `list_kind` | string | no |  | In a list: bullet or number. |
| `list_label` | string | no |  | A numbered item's label as Word draws it, such as 2. or b) or 1.3; empty for a bullet. |
| `list_level` | integer | no |  | In a list: its indent level, from 0. |
| `notes` | array of [`DocxNoteRef`](#docxnoteref) | no |  | The footnotes and endnotes it refers to. |
| `number` | integer | yes |  | Its place in the document, from 1: use it in blocks=. |
| `rows` | array of array of [`DocxCell`](#docxcell) | no |  | A table's rows of cells. |
| `style` | string | no |  | Its style's name, such as Heading 2 or Quote; left out for Normal. |
| `text` | string | no |  | A paragraph's text: tabs as \t, line breaks as \n. |
| `text_box` | boolean | no |  | True for text inside a text box or shape; it follows the paragraph it is anchored to. |
| `type` | string | yes |  | paragraph or table. |

### DocxCell

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `col_span` | integer | no |  | Columns it spans, when more than one. |
| `comments` | array of integer | no |  |  |
| `images` | array of [`DocxImage`](#docximage) | no |  |  |
| `merged_above` | boolean | no |  | True when it continues the cell above (a vertical merge): its text is empty. |
| `text` | string | yes |  | The cell's paragraphs joined by newlines; list items keep their label. |

### DocxEmbeddedFont

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `parts` | map of string | yes |  | regular, bold, italic, bold_italic: each one's part (word/fonts/font1.odttf), for sp_media with fonts=ttf. |

### DocxHeader

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `kind` | string | yes |  | default, first (the first page's) or even (even pages'). |
| `part` | string | yes |  |  |
| `text` | string | yes |  |  |
| `type` | string | yes |  | header or footer. |

### DocxImage

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `alt` | string | no |  | Its alternative text. |
| `chart` | string | no |  | A chart's part, such as word/charts/chart1.xml; sp_render shows it drawn. |
| `height_px` | integer | no |  |  |
| `part` | string | no |  | The picture's part in the zip, such as word/media/image1.png: fetch it with sp_media. |
| `url` | string | no |  | A linked picture's outside address, when it is not stored in the file. |
| `width_px` | integer | no |  | Its size on the page, in pixels at 96 per inch. |

### DocxNote

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `author` | string | no |  | A comment's author. |
| `date` | string | no |  | When a comment was made. |
| `id` | integer | yes |  |  |
| `initials` | string | no |  |  |
| `text` | string | yes |  |  |

### DocxNoteRef

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `id` | integer | yes |  | Its id in footnotes or endnotes. |
| `kind` | string | yes |  | footnote or endnote. |

### DocxProperties

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `author` | string | no |  |  |
| `created` | string | no |  |  |
| `last_modified_by` | string | no |  |  |
| `modified` | string | no |  |  |
| `pages` | integer | no |  | As Word last counted them when saving. |
| `subject` | string | no |  |  |
| `title` | string | no |  |  |
| `words` | integer | no |  |  |

### DocxSection

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `blocks` | string | yes |  | The range of blocks it covers, such as 12-30: pass it as blocks=. |
| `hash` | string | yes |  | 16 hex characters that change when any of its blocks does. Keep it and compare next time to know which sections to read again. |
| `level` | integer | no |  | 0 for a Title, 1 to 9 for a heading. |
| `number` | integer | yes |  | The heading's block number; 0 for the text before the first heading. |
| `text` | string | yes |  | The heading's text. |
| `words` | integer | yes |  |  |

### Error

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | no | one of `not_authenticated`, `not_admin`, `view_only`, `session_only`, `owner_required`, `owner_protected`, `key_minting_off`, `service_account`, `not_found`, `invalid`, `conflict`, `rate_limited`, `forbidden`, `bad_bundle`, `format_unsupported`, `app_mismatch`, `unknown_part`, `too_large`, `maintenance` | On a 4xx: why, for a program to branch on (error is for a person). The list is closed. |
| `error` | string | yes |  |  |
| `field` | string | no |  | On a 400 about one field: its name. |
| `request_id` | string | no |  | On a 5xx: the reference that finds this failure in the log. |

### File

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### IPNames

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `names` | array of object | yes |  |  |
| `names[].created_at` | string (date-time) | yes |  |  |
| `names[].name` | string | yes |  |  |
| `names[].target` | string | yes |  |  |

### Instance

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | integer or null | yes |  | Accounts in the instance, its owner seat left out. null when it is not active. |
| `archived_at` | string (date-time) or null | yes |  |  |
| `auth_overrides` | object | yes |  |  |
| `auth_overrides.api_keys_off` | boolean | no |  |  |
| `auth_overrides.invite_links_off` | boolean | no |  |  |
| `auth_overrides.passwords_off` | boolean | no |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `iid` | string | yes |  |  |
| `limits` | object | yes |  |  |
| `limits.max_accounts` | integer | yes | at least 0 | Accounts allowed. 0 uses the server's default. |
| `limits.requests_per_minute` | integer | yes | at least 0 | Requests per minute. 0 uses the server's default. |
| `limits.storage_bytes` | integer | yes | at least 0 | File bytes allowed. 0 uses the server's default. |
| `name` | string | yes |  |  |
| `status` | string | yes |  |  |

### InviteLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_by` | integer | yes |  |  |
| `created_by_name` | string | no |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `label` | string | yes |  |  |
| `live` | boolean | yes |  |  |
| `max_uses` | integer | yes |  |  |
| `remaining` | integer | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `role` | string | yes | one of `user`, `viewer` | The role each person who joins gets. |
| `used` | integer | yes |  |  |

### Item

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  | The Microsoft account that read it: pass it back as account with drive_id and item_id. |
| `ctag` | string | yes |  | Changes when the file's content changes: pass it as if_none_match to sp_read_pptx or sp_download_url. |
| `drive_id` | string | yes |  |  |
| `etag` | string | yes |  | Changes when the item or its metadata changes. |
| `file_url` | string | yes |  | Its plain address (https://host/sites/x/Shared%20Documents/a/b.pptx), as the Office desktop apps open it, where web_url may be a Doc.aspx viewer link. Empty where Microsoft gives none. |
| `folder` | boolean | yes |  |  |
| `item_id` | string | yes |  |  |
| `modified` | string (date-time) or null | yes |  |  |
| `name` | string | yes |  |  |
| `path` | string | yes |  | Its path inside its drive. |
| `size` | integer | yes |  | Bytes; a folder's is everything in it. |
| `web_url` | string | yes |  |  |

### Job

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `interrupted` | boolean | yes |  |  |
| `interval_seconds` | integer | yes |  |  |
| `last_error` | string | no |  |  |
| `last_finished` | string (date-time) | no |  |  |
| `last_note` | string | no |  |  |
| `last_ok` | boolean or null | no |  |  |
| `last_started` | string (date-time) | no |  |  |
| `name` | string | yes |  |  |
| `next_due` | string (date-time) | yes |  |  |
| `running` | boolean | yes |  |  |
| `runs` | integer | yes |  |  |

### Joined

One of these:

1. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

2. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `two_factor` | boolean | yes |  |  |

### Library

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `drive_id` | string | yes |  |  |
| `drive_type` | string | yes |  |  |
| `name` | string | yes |  |  |
| `web_url` | string | yes |  |  |

### LogDay

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `date` | string | yes |  |  |
| `entries` | array of object | yes |  |  |
| `next` | integer or null | yes |  |  |

### LogDays

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | array of object | yes |  |  |
| `dropped` | integer | yes |  |  |
| `settings` | object or null | yes |  | config.yaml's logs settings, for the owner only; null for an instance admin. |
| `total_bytes` | integer | yes |  |  |

### LoginLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `last_used_at` | string (date-time) or null | yes |  |  |
| `max_uses` | integer | yes |  | Sign-ins it allows. 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `uses` | integer | yes |  | Sign-ins so far. |

### MSAccount

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) or null | yes |  |  |
| `default` | boolean | yes |  |  |
| `last_error` | string | yes |  | Why its sign-in last failed, or empty. |
| `last_ok_at` | string (date-time) or null | yes |  | When its sign-in last worked. |
| `name` | string | yes |  |  |
| `remotes` | integer | yes |  | Remotes that read through it. |
| `source` | string | yes |  | import or sign-in. |
| `username` | string | yes |  | The Microsoft user it signed in as, when known. |

### Maintenance

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes | one of `maintenance` |  |
| `error` | string | yes |  |  |
| `maintenance` | string | yes | one of `read_only`, `full` |  |

### Me

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account_role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `announcement` | string | yes |  | server.announcement. Empty when there is none. |
| `api_doc_url` | string | yes |  | Where to read the API reference as a page for people: config/api.md in app.repo, or /docs/api when there is no repo. |
| `api_key_id` | string | no |  | API keys only. |
| `api_key_name` | string | no |  | API keys only. |
| `api_keys_enabled` | boolean | yes |  |  |
| `auth` | string | yes |  |  |
| `authenticated` | boolean | yes |  |  |
| `capabilities` | array of string | yes |  | The optional parts of that contract this app has on now: viewer_role, account_expiry, key_minting, invite_links, key_sign_in, service_accounts, key_grants, error_codes, key_rotation, admin_sessions, owner_sign_in, user_theme, instances, instance_admin_sign_in, user_data_copy, view_links, user_data_mirror, account_transfer, account_move. |
| `contract` | integer | yes |  | Which version of the portal contract this app speaks: the Portal contract section of the webserver skills' SKILL.md. |
| `csrf_token` | string | no |  | Browser sessions only. |
| `description` | string | yes |  | app.description. Empty when there is none. |
| `display_name` | string | yes |  |  |
| `files_enabled` | boolean | yes |  | files.enabled: whether the Files screen and routes are on. |
| `has_password` | boolean | yes |  |  |
| `has_pin` | boolean | yes |  |  |
| `id` | integer | yes |  |  |
| `instance` | object or null | no |  | The instance this credential belongs to. Absent in control. |
| `instance.id` | string | yes |  |  |
| `instance.name` | string | no |  | The owner's name for it: for the owner only. |
| `invite_links_enabled` | boolean | yes |  | Whether invite links are on. |
| `is_owner` | boolean | yes |  |  |
| `key` | [`MeKey`](#mekey) | no |  | API keys only: what this key may do. |
| `kind` | string | yes | one of `person`, `service`, `owner` | person, or service for an account that only has API keys and is never signed into (ProjectPortal's own). |
| `login_link` | [`LoginLink`](#loginlink) or null | yes |  | Your own live login link, or null. |
| `logs_enabled` | boolean | yes |  |  |
| `logs_ui_clicks` | boolean | yes |  |  |
| `maintenance` | string | yes | one of `none`, `read_only`, `full` |  |
| `may_mint_keys` | boolean | no |  | API keys only: whether this key may make keys for other accounts. |
| `mcp_doc_url` | string | yes |  | Where to read the MCP tools as a page for people: config/mcp.md in app.repo, or /docs/mcp when there is no repo. |
| `mcp_enabled` | boolean | yes |  | server.mcp: whether POST /mcp answers. |
| `mcp_url` | string | yes |  | Where to read the MCP reference: config/mcp.json in app.repo, or /api/mcp.json when there is no repo. Only with server.mcp on. |
| `openapi_url` | string | yes |  | Where to read this API's reference: config/api.json in app.repo, or /api/api.json when there is no repo. |
| `owner` | boolean | yes |  | Whether this is the owner's account: the same as is_owner, under portal contract v3's name. |
| `password_blocked` | boolean | yes |  |  |
| `passwords_enabled` | boolean | yes |  |  |
| `repo` | string | yes |  | app.repo without a trailing / or .git: where the source lives. Empty when it is not set. |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` | The effective role: never higher than an API key's own. A viewer may read, and change nothing. |
| `scope` | string | yes |  | c for the owner's control session, else the id of the instance this credential belongs to. |
| `shortcuts` | map of string | yes |  | The keyboard shortcuts you changed, by action. Mod is Cmd on a Mac and Ctrl elsewhere. |
| `show_about` | boolean | yes |  | app.show_about: whether the menu has About. |
| `skill` | string | no |  | The webserver skill this app was scaffolded from (go-webserver or python-webserver), from its .skill-origin.yaml. Absent when that is not known. |
| `skill_commit` | string | no |  | The skill's commit this app was scaffolded from or last upgraded to, from its .skill-origin.yaml. Absent when that is not known. |
| `sp_write_enabled` | boolean | yes |  | sharepoint.write_enabled (with files.enabled): whether SharePoint writes exist here at all. |
| `sp_writes` | boolean | yes |  | Your own switch: whether your account may write to SharePoint. A write needs all three. |
| `sp_writes_global` | boolean | yes |  | The admins' switch: whether SharePoint writes are on for everyone. |
| `theme_id` | string | yes |  | The theme you use. Empty: the first. |
| `themes` | array of [`Theme`](#theme) or null | yes |  | Your themes (see the Theme schema): your own list, else the app's defaults, else null for the built-in ones. |
| `themes_builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes_custom` | boolean | yes |  | Whether you have your own list rather than following the defaults. |
| `two_factor` | boolean | yes |  |  |
| `two_factor_enabled` | boolean | yes |  |  |
| `username` | string | yes |  |  |
| `version` | string | yes |  | The running build. dev when none was stamped. |
| `viewing` | object or null | no |  | Only for a browser opened through a view link: this account is being shown read-only to whoever holds the link. |
| `viewing.label` | string | yes |  |  |
| `viewing.link_id` | string | yes |  |  |
| `viewing.show_banner` | boolean | yes |  |  |
| `webhooks_enabled` | boolean | yes |  | webhooks.enabled: whether webhooks are sent. |

### MeKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) | no |  | When the key stops working. Absent when it never does. |
| `id` | string | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `name` | string | yes |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` | The key's own role. The role it acts with is the lower of this and the account's. |

### MediaPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `content_type` | string | yes |  |  |
| `data_base64` | string | yes |  | The part's bytes, base64. |
| `decode_error` | string | no |  | With fonts=ttf, why this font part could not be unpacked; the part is then sent as stored. |
| `decoded_from` | string | no |  | With fonts=ttf, what the part was before: eot, eot-mtx (compressed), odttf (obfuscated) or ttf (already plain). |
| `part` | string | yes |  |  |
| `size` | integer | yes |  | Bytes. |

### Member

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `id` | integer | yes |  |  |

### Mirror

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | yes |  |  |
| `from_user_id` | integer | yes |  |  |
| `id` | integer | yes |  |  |
| `last_error` | string | yes |  |  |
| `last_report` | array of [`MirrorPart`](#mirrorpart) | yes |  |  |
| `last_sync_at` | string (date-time) or null | yes |  |  |
| `not_mirrored` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  |  |
| `on_name_clash` | string | yes |  |  |
| `to_user_id` | integer | yes |  |  |
| `two_way` | boolean | yes |  |  |

### MirrorPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `conflicts` | integer | yes |  | Two-way: records changed on both sides; the later change won. |
| `copied` | integer | yes |  | New records copied to the other side. |
| `deleted` | integer | yes |  | Copies deleted because their record was. |
| `name` | string | yes |  |  |
| `skipped` | integer | yes |  | Records left out: a name clash under skip, or one the part could not copy now. |
| `updated` | integer | yes |  | Copies brought up to date. |

### NewAPIKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `credential` | string | yes |  | Shown in this response only, and never recoverable. |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `user_id` | integer | yes |  |  |

### PortalAccount

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `id` | integer | yes |  |  |
| `keys` | array of [`APIKey`](#apikey) | yes |  | Its live keys, newest first. |
| `signs_in_owner` | boolean | yes |  | Whether it may sign you, the owner, in (owner_sign_in). |

### PptxBox

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `height` | integer | yes |  |  |
| `height_px` | number | yes |  |  |
| `width` | integer | yes |  |  |
| `width_px` | number | yes |  |  |
| `x` | integer | yes |  |  |
| `x_px` | number | yes |  |  |
| `y` | integer | yes |  |  |
| `y_px` | number | yes |  |  |

### PptxBullet

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `char` | string | no |  |  |
| `color` | string or null | no |  | #RRGGBB, scheme colors resolved through the theme; null when it could not be. |
| `font` | string | no |  |  |
| `scheme` | string | no |  | A numbered bullet's style, such as arabicPeriod. |
| `start` | integer | no |  |  |
| `type` | string | yes |  | char, number or picture. |

### PptxCrop

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `bottom` | number | yes |  |  |
| `left` | number | yes |  |  |
| `right` | number | yes |  |  |
| `top` | number | yes |  |  |

### PptxEmbeddedFont

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `parts` | map of string | yes |  | regular, bold, italic, bold_italic: each one's part (ppt/fonts/font1.fntdata), for sp_media. |
| `typeface` | string | yes |  |  |

### PptxFill

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `alpha` | number | no |  | Opacity 0..1, when not opaque. |
| `angle` | number | no |  | A linear gradient's angle in degrees. |
| `background` | string or null | no |  | A pattern's background color. |
| `color` | string or null | no |  | #RRGGBB, scheme colors resolved through the theme; null when it could not be. |
| `hash` | string | no |  | The picture's crc32 and byte size from the zip's directory, such as 1a2b3c4d-52114: equal hashes are the same picture. |
| `image_part` | string | no |  | A picture fill's part in the zip: fetch it with sp_media. |
| `source` | string | no |  | A background's: slide, layout or master, whichever set it. |
| `stops` | array of [`PptxGradientStop`](#pptxgradientstop) | no |  |  |
| `theme_style` | integer | no |  | A background from the theme's fill styles: its index. |
| `type` | string | yes |  | solid, gradient, picture, pattern, none or group. |

### PptxFontSet

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `cs` | string | yes |  | Complex script. |
| `ea` | string | yes |  | East Asian. |
| `latin` | string | yes |  |  |

### PptxGradientStop

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `color` | string or null | yes |  | #RRGGBB, scheme colors resolved through the theme; null when it could not be. |
| `position` | number | yes |  | Percent along the gradient. |

### PptxLine

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `color` | string or null | no |  | #RRGGBB, scheme colors resolved through the theme; null when it could not be. |
| `dash` | string | no |  |  |
| `type` | string | yes |  | solid or none. |
| `width_pt` | number | no |  |  |

### PptxParagraph

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `alignment` | string | yes |  | left, center, right, justify or distributed. |
| `bullet` | [`PptxBullet`](#pptxbullet) | no |  |  |
| `indent_left` | integer | no |  | EMU. |
| `level` | integer | yes |  | Indent level, from 0. |
| `line_spacing` | [`PptxSpacing`](#pptxspacing) | no |  |  |
| `runs` | array of [`PptxRun`](#pptxrun) | yes |  |  |
| `space_after` | [`PptxSpacing`](#pptxspacing) | no |  |  |
| `space_before` | [`PptxSpacing`](#pptxspacing) | no |  |  |
| `text` | string | yes |  |  |

### PptxRun

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `baseline` | number | no |  | Percent raised (positive) or lowered: 30 is superscript. |
| `bold` | boolean | no |  |  |
| `color` | string or null | no |  | #RRGGBB, scheme colors resolved through the theme; null when it could not be. |
| `field` | string | no |  | A field's kind, such as slidenum: its text is what was last shown. |
| `font` | string | no |  | The latin typeface, theme fonts (+mj-lt, +mn-lt) resolved. |
| `font_complex` | string | no |  |  |
| `font_east_asian` | string | no |  |  |
| `hyperlink` | string | no |  | The link's address, or the slide part it jumps to. |
| `italic` | boolean | no |  |  |
| `script` | string | no |  | super or sub, when baseline is set. |
| `size_pt` | number | no |  |  |
| `strike` | boolean | no |  |  |
| `text` | string | yes |  | A line break is a run whose text is a newline. |
| `underline` | boolean | no |  |  |

### PptxShape

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `adjust` | map of number | no |  | The shape's own adjust values (a:avLst), such as roundRect's adj (corner radius, 100000 = the shorter side) or a callout's adj1 and adj2 (its tail's tip). Presets not given here use their defaults; path_svg already applies both. |
| `alt_text` | string | no |  |  |
| `box` | [`PptxBox`](#pptxbox) | yes |  |  |
| `chart_part` | string | no |  |  |
| `children` | array of [`PptxShape`](#pptxshape) | no |  | A group's shapes, positioned on the slide. |
| `content_type` | string | no |  |  |
| `crop` | [`PptxCrop`](#pptxcrop) | no |  |  |
| `fill` | [`PptxFill`](#pptxfill) | no |  |  |
| `flip_h` | boolean | no |  |  |
| `flip_v` | boolean | no |  |  |
| `geometry` | string | no |  | Preset shape such as rect, roundRect, ellipse; or custom. |
| `graphic_type` | string | no |  | What another graphic frame holds, such as diagram (SmartArt). |
| `hash` | string | no |  | The picture's crc32 and byte size, such as 1a2b3c4d-52114: equal hashes are the same picture. |
| `id` | integer | yes |  |  |
| `image_part` | string | no |  | A picture's part in the zip, such as ppt/media/image3.png: fetch it with sp_media. |
| `image_url` | string | no |  | A linked (not embedded) picture's address. |
| `kind` | string | yes |  | text, picture, table, group, connector, chart or other. |
| `line` | [`PptxLine`](#pptxline) | no |  |  |
| `name` | string | yes |  |  |
| `paragraphs` | array of [`PptxParagraph`](#pptxparagraph) | no |  |  |
| `path_svg` | string | no |  | The exact outline as SVG path data, from the ECMA-376 preset definition or the shape's custom geometry with its adjust values. In px in the shape's own box: origin at the box's top-left, before rotation and flips, which apply about the box's centre. |
| `paths` | array of [`PptxShapePath`](#pptxshapepath) | no |  | path_svg split into its parts, given only when some part is unfilled, unstroked, or shaded lighter or darker (a can's lid, a cube's sides). |
| `placeholder` | string | no |  | Its placeholder type (title, body, ctrTitle, subTitle, dt, ftr, sldNum...), when it is one. |
| `rotation` | number | no |  | Degrees clockwise. |
| `size` | integer | no |  | A picture's bytes. |
| `table` | [`PptxTable`](#pptxtable) | no |  |  |
| `text_frame` | [`PptxTextFrame`](#pptxtextframe) | no |  |  |
| `text_rect` | [`PptxTextRect`](#pptxtextrect) | no |  |  |

### PptxShapePath

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `d` | string | yes |  | SVG path data, in px in the shape's own box. |
| `fill` | string | yes |  | norm (the shape's fill), none (outline only), or lighten, lightenLess, darken, darkenLess: the fill made lighter or darker, as on a can's lid or a cube's sides. |
| `stroke` | boolean | yes |  | False when this part is filled but has no outline. |

### PptxSlideSize

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `height` | integer | yes |  | EMU. |
| `height_px` | number | yes |  |  |
| `width` | integer | yes |  | EMU. |
| `width_px` | number | yes |  | Always 1920: every _px value is on a slide this wide. |

### PptxSpacing

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `percent` | number | no |  |  |
| `pt` | number | no |  |  |

### PptxTable

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `column_widths` | array of integer | yes |  | EMU. |
| `flags` | array of string | no |  | Which of firstRow, firstCol, lastRow, lastCol, bandRow, bandCol the style applies. |
| `rows` | array of [`PptxTableRow`](#pptxtablerow) | yes |  |  |
| `style_id` | string | no |  | The table style's GUID. |

### PptxTableCell

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `fill` | [`PptxFill`](#pptxfill) | no |  |  |
| `grid_span` | integer | yes |  | Columns it spans. |
| `merged` | boolean | no |  | Covered by a neighbour's span. |
| `paragraphs` | array of [`PptxParagraph`](#pptxparagraph) | yes |  |  |
| `row_span` | integer | yes |  | Rows it spans. |
| `text` | string | yes |  |  |

### PptxTableRow

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `cells` | array of [`PptxTableCell`](#pptxtablecell) | yes |  |  |
| `height` | integer | yes |  | EMU. |

### PptxTextFrame

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `anchor` | string | yes |  | Vertical placement: top, middle or bottom. |
| `autofit` | string | no |  | normAutofit (shrink text), spAutoFit (grow shape) or noAutofit. |
| `insets` | array of integer | yes |  | Left, top, right, bottom margins in EMU. |
| `vertical` | string | no |  | Text direction when not horizontal, such as vert270. |
| `wrap` | boolean | yes |  |  |

### PptxTextRect

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `bottom` | number | yes |  |  |
| `left` | number | yes |  |  |
| `right` | number | yes |  |  |
| `top` | number | yes |  |  |

### PptxTheme

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `colors` | map of string or null | yes |  | The 12 scheme colors as #RRGGBB: dk1, lt1, dk2, lt2, accent1..accent6, hlink, folHlink. |
| `fonts` | [`PptxThemeFonts`](#pptxthemefonts) | yes |  |  |

### PptxThemeFonts

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `major` | [`PptxFontSet`](#pptxfontset) | yes |  | Headings (+mj-...). |
| `minor` | [`PptxFontSet`](#pptxfontset) | yes |  | Body text (+mn-...). |

### PruneResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `bytes_after` | integer | yes |  |  |
| `bytes_before` | integer | yes |  |  |
| `compressed` | integer | yes |  |  |
| `deleted` | integer | yes |  |  |

### Remote

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account` | string | yes |  | The Microsoft account it reads through. |
| `drive_id` | string | yes |  |  |
| `drive_name` | string | yes |  |  |
| `drive_type` | string | yes |  | documentLibrary, business or personal. |
| `name` | string | yes |  |  |
| `source` | string | yes |  |  |
| `user_id` | integer | yes |  | The account whose remote it is. |
| `web_url` | string | yes |  |  |
| `writable` | boolean | yes |  | Whether it takes uploads (sp_upload, sp_replace) while sharepoint.write_enabled is on. Only an admin's browser session changes it. |

### RenderedPage

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `data_base64` | string | yes |  | The PNG, base64. |
| `height` | integer | yes |  | Pixels. |
| `number` | integer | yes |  | The page's 1-based position in the PDF. |
| `size` | integer | yes |  | Bytes of the PNG. |
| `width` | integer | yes |  | Pixels. |

### Revoked

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `api_keys` | integer | yes |  |  |
| `login_links` | integer | yes |  |  |
| `passwords` | integer | yes |  |  |
| `sessions` | integer | yes |  |  |

### RotatedKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  | The key's new credential, shown in this response only. The old one stopped working. |

### Session

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `current` | boolean | yes |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `ip` | string | no |  |  |
| `ip_name` | string | no |  | What the owner calls this address on the Logs screen. The owner's own list only. |
| `label` | string | no |  | The name you gave this device. |
| `last_seen_at` | string (date-time) | no |  |  |
| `user_agent` | string | no |  |  |

### SettingsResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `applied` | array of string or null | yes |  |  |
| `changes` | array of object or null | yes |  |  |
| `restart` | array of string or null | yes |  |  |
| `scripts` | array of string or null | yes |  |  |
| `unchanged` | array of string or null | yes |  |  |
| `version` | string | yes |  |  |

### SettingsSnapshot

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | object or null | yes |  |  |
| `error.at` | string (date-time) | yes |  |  |
| `error.message` | string | yes |  |  |
| `error.origin` | string | yes |  |  |
| `file` | string | yes |  |  |
| `in_container` | boolean | yes |  |  |
| `secret_file` | string | yes |  |  |
| `sections` | array of object | yes |  |  |
| `sections[].help` | string | yes |  |  |
| `sections[].keys` | array of object | yes |  |  |
| `sections[].keys[].apply` | string | yes |  |  |
| `sections[].keys[].default` | any | yes |  |  |
| `sections[].keys[].file_only` | boolean | yes |  | A path: change it in config.yaml, never here. |
| `sections[].keys[].help` | string | yes |  |  |
| `sections[].keys[].in_file` | boolean | yes |  |  |
| `sections[].keys[].key` | string | yes |  |  |
| `sections[].keys[].locked` | boolean | yes |  |  |
| `sections[].keys[].name` | string | yes |  |  |
| `sections[].keys[].pending_restart` | boolean | yes |  |  |
| `sections[].keys[].running` | any | yes |  |  |
| `sections[].keys[].type` | string | yes |  |  |
| `sections[].keys[].value` | any | yes |  |  |
| `sections[].name` | string | yes |  |  |
| `stale` | boolean | yes |  |  |
| `version` | string | yes |  | Send it back when saving: a changed file is refused with a 409. |
| `writable` | boolean | yes |  |  |

### SignIn

One of these:

1. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

2. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `two_factor` | boolean | yes |  |  |

### Slide

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `background` | [`PptxFill`](#pptxfill) | no |  |  |
| `hash` | string | no |  | With detail=layout or index, 16 hex characters that change when the slide's XML, layout, master, theme, notes or any picture, chart or media it uses changes (from the zip's directory, so free). Keep it and compare next time to know which slides to read again. |
| `hidden` | boolean | no |  |  |
| `id` | integer | yes |  | The slide's id from presentation.xml: it stays the same when slides are moved or renumbered (0 for a slide the deck does not list). Use it as slides=id:N. |
| `layout` | string | no |  | Its slide layout's name. |
| `notes` | string | no |  | The speaker notes' text. |
| `number` | integer | yes |  | With detail=text, the number in its part's name; with detail=layout or index, its place in the deck, from 1. |
| `paragraphs` | array of string | no |  | The slide's text, one paragraph each, empty ones left out; a table gives one entry per cell, empty cells kept as "". |
| `part` | string | no |  | Its part in the zip, such as ppt/slides/slide3.xml. |
| `shapes` | array of [`PptxShape`](#pptxshape) | no |  |  |
| `title` | string | no |  | With detail=index, the text of its title placeholder, or empty. |

### Theme

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accent` | string | yes |  | The main color: what you can press. |
| `background` | string | no |  | The page. Left out: the mode's own. |
| `button` | object or null | no |  | How the theme's buttons look. A choice left out is the default (rounded, normal, raised, normal). |
| `button.case` | string | no | one of `normal`, `upper` |  |
| `button.depth` | string | no | one of `flat`, `raised`, `glossy` |  |
| `button.shape` | string | no | one of `square`, `soft`, `rounded`, `pill` |  |
| `button.weight` | string | no | one of `normal`, `medium`, `bold` |  |
| `dark` | object or null | no |  | A light theme's colors for dark mode, kept while it is light. Switching the theme to dark swaps them in. A light theme's light (or a dark theme's dark) is dropped. |
| `dark.accent` | string | yes |  | The main color: what you can press. |
| `dark.background` | string | no |  | The page. Left out: the mode's own. |
| `dark.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `dark.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `dark.surface` | string | no |  | Cards. Left out: the mode's own. |
| `id` | string | yes |  | Lower-case letters, digits, - and _, up to 32. |
| `light` | object or null | no |  | A dark theme's colors for light mode, kept while it is dark. Switching the theme to light swaps them in. |
| `light.accent` | string | yes |  | The main color: what you can press. |
| `light.background` | string | no |  | The page. Left out: the mode's own. |
| `light.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `light.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `light.surface` | string | no |  | Cards. Left out: the mode's own. |
| `mode` | string | yes | one of `light`, `dark` |  |
| `name` | string | yes |  | 1 to 60 characters. |
| `overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `surface` | string | no |  | Cards. Left out: the mode's own. |

### TransferPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clashes` | array of string | yes |  | The bundle's names the account already had, at most 50; the counts cover the rest. |
| `imported` | integer | yes |  | Records imported as new ones. |
| `merged` | integer | yes |  | Records whose items went into the account's record of the same name (on_name_clash merge). |
| `name` | string | yes |  | The part: a kind of record, as the app registered it. |
| `skipped` | integer | yes |  | Records not imported: a name clash under skip, what the account already had of its own, or a file whose bytes the bundle does not hold. |

### User

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `disabled` | boolean | yes |  | Switched off, or its expiry has passed. |
| `display_name` | string | yes |  |  |
| `expired` | boolean | yes |  | Whether expires_at has passed. |
| `expires_at` | string (date-time) or null | yes |  | When the account stops working, or null for never. |
| `has_password` | boolean | yes |  |  |
| `id` | integer | yes |  |  |
| `kind` | string | yes | one of `person`, `service`, `owner` | person; service for an account with API keys only (ProjectPortal's own); owner for the owner's own account in an instance. |
| `login_link` | [`LoginLink`](#loginlink) or null | yes |  | The account's live login link, or null. |
| `owner` | boolean | yes |  |  |
| `password_blocked` | boolean | yes |  |  |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `sp_writes` | boolean | yes |  | Whether the account has turned on its own SharePoint writes. |
| `two_factor` | boolean | yes |  |  |
| `username` | string | yes |  | Empty until a password is set. |

### UserDataNotCopied

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `reason` | string | yes |  |  |

### UserDataPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clashes` | array of string | yes |  | The source's names the target already had, at most 50; the counts cover the rest. |
| `copied` | integer | yes |  | Records copied as new ones. |
| `merged` | integer | yes |  | Records whose items went into the target's record of the same name (on_name_clash merge). |
| `name` | string | yes |  | The part: a kind of record, as the app registered it. |
| `skipped` | integer | yes |  | Records not copied: a name clash under skip, or what the target already had of its own. |

### ViewLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | yes |  | Whether the view opens without the visitor pressing Open view. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | yes |  | Who made it: the account itself, or an admin. |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `id` | string | yes |  |  |
| `label` | string | yes |  |  |
| `last_used_at` | string (date-time) or null | yes |  |  |
| `live` | boolean | yes |  | Whether it still opens the account: not revoked, expired or used up. |
| `max_uses` | integer | yes |  | Visits it allows. 0 when unlimited. |
| `revoked_at` | string (date-time) or null | yes |  |  |
| `show_banner` | boolean | yes |  | Whether the visitor sees a banner saying this is a read-only view. |
| `user_id` | integer | yes |  |  |
| `uses` | integer | yes |  | Visits so far. |

### Webhook

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `enabled` | boolean | yes |  |  |
| `events` | array of string | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `url` | string | yes |  |  |

### WebhookDelivery

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `attempts` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `event` | string | yes |  |  |
| `finished_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_error` | string | no |  |  |
| `last_status` | integer | no |  |  |
| `next_attempt_at` | string (date-time) | yes |  |  |
| `status` | string | yes |  |  |

### XlsxComment

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `author` | string | yes |  |  |
| `text` | string | yes |  |  |

### XlsxName

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `refers_to` | string | yes |  | Such as Sheet1!$A$1:$C$10. |
| `sheet` | string | no |  | The sheet it belongs to, when it is not workbook-wide. |

### XlsxProperties

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `author` | string | no |  |  |
| `last_modified_by` | string | no |  |  |
| `modified` | string | no |  |  |
| `title` | string | no |  |  |

### XlsxSheet

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dimension` | string | no |  | The used range Excel recorded, such as A1:H45; may be empty or stale for files not saved by Excel. |
| `hash` | string | yes |  | 16 hex characters that change when the sheet, its comments or tables change (from the zip's directory, so free). Excel keeps all sheets' text in one shared table, so a change to text anywhere changes every sheet's hash. |
| `kind` | string | yes |  | worksheet, chart or dialog; only a worksheet has cells. |
| `name` | string | yes |  |  |
| `number` | integer | yes |  | Its place in the workbook, from 1: usable as sheet=. |
| `state` | string | yes |  | visible, hidden or veryHidden. |
| `tables` | array of [`XlsxTable`](#xlsxtable) | no |  |  |

### XlsxTable

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `columns` | array of string | yes |  | Its column headers. |
| `name` | string | yes |  |  |
| `range` | string | yes |  | Its cells, header row included, such as A1:D40. |
