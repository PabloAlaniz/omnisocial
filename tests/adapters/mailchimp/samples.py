"""Respuestas de Mailchimp con la forma de su especificación (Marketing API 3.0), sin datos reales."""

from __future__ import annotations

from omnisocial.network import HttpResponse

BASE = "https://us21.api.mailchimp.com/3.0/"
TOKEN_URL = "https://login.mailchimp.com/oauth2/token"
METADATA_URL = "https://login.mailchimp.com/oauth2/metadata"

AUDIENCE = "a1b2c3d4e5"
OTHER_AUDIENCE = "f6g7h8i9j0"

METADATA = {
    "dc": "us21",
    "role": "owner",
    "accountname": "Marca",
    "user_id": 1001,
    "login_url": "https://login.mailchimp.com",
    "api_endpoint": "https://us21.api.mailchimp.com",
}

ACCOUNT = {"account_id": "8d3a3db4d97663a9074efcc16", "account_name": "Marca", "email": "equipo@ejemplo.com"}

AUDIENCES = {
    "lists": [
        {"id": AUDIENCE, "name": "Newsletter"},
        {"id": OTHER_AUDIENCE, "name": "Clientes"},
        {"name": "x"},
    ],
    "total_items": 3,
}


def report(
    campaign_id: str, *, audience: str = AUDIENCE, sent: str = "2026-11-20T13:00:00+00:00"
) -> dict[str, object]:
    return {
        "id": campaign_id,
        "campaign_title": "Novedades de noviembre",
        "type": "regular",
        "list_id": audience,
        "list_name": "Newsletter",
        "subject_line": "Lo nuevo de este mes",
        "preview_text": "Tres cosas para leer",
        "emails_sent": 1000,
        "abuse_reports": 1,
        "unsubscribed": 4,
        "send_time": sent,
        "bounces": {"hard_bounces": 3, "soft_bounces": 7, "syntax_errors": 0},
        "forwards": {"forwards_count": 2, "forwards_opens": 5},
        "opens": {"opens_total": 640, "unique_opens": 410, "open_rate": 0.414, "last_open": sent},
        "clicks": {
            "clicks_total": 90,
            "unique_clicks": 70,
            "unique_subscriber_clicks": 61,
            "click_rate": 0.0616,
            "last_click": sent,
        },
        "industry_stats": {"type": "Media", "open_rate": 0.22, "click_rate": 0.04, "bounce_rate": 0.01},
        "list_stats": {"sub_rate": 12.5, "unsub_rate": 1.5, "open_rate": 38.2, "click_rate": 5.1},
        "timeseries": [
            {
                "timestamp": "2026-11-20T13:00:00+00:00",
                "emails_sent": 1000,
                "unique_opens": 120,
                "recipients_clicks": 9,
            },
            {
                "timestamp": "2026-11-20T14:00:00+00:00",
                "emails_sent": 0,
                "unique_opens": 80,
                "recipients_clicks": 14,
            },
            {"emails_sent": 0},
        ],
        "ecommerce": {"total_orders": 0, "total_spent": 0, "total_revenue": 0, "currency_code": "USD"},
    }


REPORT_LIST: list[dict[str, object]] = [
    report("c0000000a1", sent="2026-11-10T13:00:00+00:00"),
    report("c0000000a2", sent="2026-11-20T13:00:00+00:00"),
    report("c0000000b1", audience=OTHER_AUDIENCE),
    {"campaign_title": "sin id"},
]
REPORTS = {"reports": REPORT_LIST, "total_items": 4}

ACTIVITY = {
    "list_id": AUDIENCE,
    "total_items": 3,
    "activity": [
        {
            "day": "2026-11-30",
            "emails_sent": 1000,
            "unique_opens": 410,
            "recipient_clicks": 61,
            "subs": 9,
            "unsubs": 4,
        },
        {
            "day": "2026-11-29",
            "emails_sent": 0,
            "unique_opens": 12,
            "recipient_clicks": 1,
            "subs": 3,
            "unsubs": 0,
        },
        {"day": "no es un día", "subs": 99},
        {"subs": 99},
    ],
}

CLICKS = {
    "urls_clicked": [
        {
            "id": "u1",
            "url": "https://ejemplo.com/nota",
            "total_clicks": 60,
            "click_percentage": 0.66,
            "unique_clicks": 48,
            "unique_click_percentage": 0.68,
            "last_click": "2026-11-21T10:00:00+00:00",
        },
        {"url": "https://ejemplo.com/tienda", "total_clicks": 30, "unique_clicks": 22},
        {"total_clicks": 1},
    ],
    "total_items": 3,
}

DOMAINS = {
    "domains": [
        {
            "domain": "gmail.com",
            "emails_sent": 700,
            "bounces": 4,
            "opens": 300,
            "clicks": 50,
            "unsubs": 3,
            "delivered": 696,
        },
        {"domain": "outlook.com", "emails_sent": 200, "opens": 80, "opens_pct": 0.4},
    ],
    "total_sent": 1000,
}

LOCATIONS = {
    "locations": [
        {"country_code": "AR", "region": "B", "region_name": "Buenos Aires", "opens": 300},
        {"country_code": "UY", "region": "", "region_name": "Rest of Country", "opens": 40},
        {"region": "X", "opens": 1},
    ],
    "total_items": 3,
}

CAMPAIGN = {"archive_url": "http://eepurl.com/abc", "long_archive_url": "https://mailchi.mp/marca/novedades"}


def problem(status: int, title: str, detail: str = "no") -> HttpResponse:
    return HttpResponse(
        status,
        {
            "type": "https://mailchimp.com/developer/marketing/docs/errors/",
            "title": title,
            "status": status,
            "detail": detail,
        },
        "",
    )
