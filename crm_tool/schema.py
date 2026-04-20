"""Schema creation and seed helpers for the SQLite CRM."""

from __future__ import annotations

import re
import sqlite3

SEED_PRODUCTS = [
    ("Gestión 360", "G360", "POS, inventario y control operativo para retail y pequeños negocios."),
    (
        "ChefIA — Plan Esencial",
        "CHEFIA-ESENCIAL",
        "Suscripción SaaS al dashboard ChefIA con acceso completo: inventario, personal, ventas y sugerencias IA. Trial de 7 días. Plan mensual $299 MXN.",
    ),
    (
        "ChefIA — Plan Anual",
        "CHEFIA-ANUAL",
        "Suscripción anual de ChefIA con inventario, personal, ventas y sugerencias IA. Precio anual $2,400 MXN con ahorro aproximado de $1,188 MXN frente al mensual.",
    ),
    (
        "NomIA",
        "NOMIA",
        "SaaS de RH y nómina para PYMES mexicanas con cumplimiento CFDI/IMSS e IA. Planes mensual y anual (Emprendedor, Crecimiento, PYME) con trial de 14 días.",
    ),
    ("NovaMind", "NOVA", "Captura, organización y seguimiento de conversaciones y leads."),
    ("Smart Ink Automation", "SIA", "Automatizaciones y flujos operativos para pymes."),
    ("DronShots CUU", "DRON", "Contenido y levantamiento visual para marketing y promoción local."),
]


def initialize_schema(connection: sqlite3.Connection) -> None:
    """Create all CRM tables and indexes if they do not exist."""

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS businesses (
            local_id INTEGER PRIMARY KEY AUTOINCREMENT,
            biz_id TEXT NOT NULL UNIQUE,
            denue_id TEXT UNIQUE,
            establishment_name TEXT,
            razon_social TEXT,
            activity TEXT,
            phone TEXT,
            email TEXT,
            website TEXT,
            address TEXT,
            locality TEXT,
            municipality TEXT,
            state TEXT,
            postal_code TEXT,
            latitude REAL,
            longitude REAL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            is_customer INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            customer_since TEXT,
            support_status TEXT,
            notes_summary TEXT,
            first_contact_date TEXT,
            last_contact_date TEXT,
            last_visit_date TEXT,
            visit_count INTEGER NOT NULL DEFAULT 0,
            contacted_count INTEGER NOT NULL DEFAULT 0,
            current_status TEXT,
            follow_up_needed INTEGER NOT NULL DEFAULT 0,
            follow_up_date TEXT,
            owner_name TEXT,
            preferred_contact_method TEXT
        );

        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL UNIQUE,
            product_code TEXT NOT NULL UNIQUE,
            description TEXT,
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS business_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            relation_type TEXT NOT NULL,
            status TEXT,
            interest_level TEXT,
            last_discussed_at TEXT,
            notes TEXT,
            FOREIGN KEY (business_id) REFERENCES businesses(local_id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE,
            UNIQUE (business_id, product_id, relation_type)
        );

        CREATE TABLE IF NOT EXISTS interactions (
            interaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            interaction_type TEXT NOT NULL,
            interaction_date TEXT NOT NULL,
            channel TEXT NOT NULL,
            summary TEXT NOT NULL,
            notes TEXT,
            next_action TEXT,
            next_follow_up_date TEXT,
            outcome TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses(local_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS tags (
            tag_id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag_name TEXT NOT NULL,
            tag_type TEXT NOT NULL,
            UNIQUE (tag_name, tag_type)
        );

        CREATE TABLE IF NOT EXISTS business_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses(local_id) ON DELETE CASCADE,
            FOREIGN KEY (tag_id) REFERENCES tags(tag_id) ON DELETE CASCADE,
            UNIQUE (business_id, tag_id)
        );

        CREATE INDEX IF NOT EXISTS idx_businesses_biz_id ON businesses (biz_id);
        CREATE INDEX IF NOT EXISTS idx_businesses_denue_id ON businesses (denue_id);
        CREATE INDEX IF NOT EXISTS idx_businesses_status ON businesses (current_status);
        CREATE INDEX IF NOT EXISTS idx_businesses_municipality ON businesses (municipality);
        CREATE INDEX IF NOT EXISTS idx_businesses_follow_up_needed ON businesses (follow_up_needed);
        CREATE INDEX IF NOT EXISTS idx_businesses_follow_up_date ON businesses (follow_up_date);
        CREATE INDEX IF NOT EXISTS idx_businesses_is_customer ON businesses (is_customer);
        CREATE INDEX IF NOT EXISTS idx_businesses_last_contact_date ON businesses (last_contact_date);
        CREATE INDEX IF NOT EXISTS idx_businesses_last_visit_date ON businesses (last_visit_date);

        CREATE INDEX IF NOT EXISTS idx_business_products_product_id ON business_products (product_id);
        CREATE INDEX IF NOT EXISTS idx_business_products_relation_type ON business_products (relation_type);
        CREATE INDEX IF NOT EXISTS idx_business_products_status ON business_products (status);

        CREATE INDEX IF NOT EXISTS idx_interactions_business_date
            ON interactions (business_id, interaction_date DESC);

        CREATE INDEX IF NOT EXISTS idx_tags_name ON tags (tag_name);
        CREATE INDEX IF NOT EXISTS idx_tags_type ON tags (tag_type);
        """
    )
    seed_products(connection)
    connection.commit()


def seed_products(connection: sqlite3.Connection) -> None:
    """Insert default products if they are missing."""

    for product_name, product_code, description in SEED_PRODUCTS:
        connection.execute(
            """
            INSERT INTO products (product_name, product_code, description, is_active)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(product_name) DO UPDATE SET
                product_code = excluded.product_code,
                description = COALESCE(products.description, excluded.description)
            """,
            (product_name, product_code, description),
        )


def slug_product_code(value: str) -> str:
    """Build a short product code when the CLI adds a custom product."""

    letters = re.sub(r"[^A-Z0-9]+", "", value.upper())
    return (letters[:8] or "PROD").strip()
