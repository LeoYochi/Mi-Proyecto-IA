CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_m01

CREATE TABLE roles (
    id VARCHAR(32) NOT NULL, 
    name VARCHAR(80) NOT NULL, 
    CONSTRAINT pk_roles PRIMARY KEY (id), 
    CONSTRAINT uq_roles_name UNIQUE (name)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE workshops (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    name VARCHAR(120) NOT NULL, 
    slug VARCHAR(64) NOT NULL, 
    CONSTRAINT pk_workshops PRIMARY KEY (id), 
    CONSTRAINT uq_workshops_slug UNIQUE (slug)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE users (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    workshop_id INTEGER NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    email VARCHAR(254) NOT NULL, 
    `role` VARCHAR(32) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    active BOOL NOT NULL, 
    failures INTEGER NOT NULL, 
    locked_until DATETIME, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT fk_users_workshop_id_workshops FOREIGN KEY(workshop_id) REFERENCES workshops (id), 
    CONSTRAINT fk_users_role_roles FOREIGN KEY(`role`) REFERENCES roles (id), 
    CONSTRAINT uq_users_workshop_email UNIQUE (workshop_id, email)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE INDEX ix_users_workshop_id ON users (workshop_id);

CREATE TABLE sessions (
    id VARCHAR(64) NOT NULL, 
    user_id INTEGER NOT NULL, 
    refresh_hash VARCHAR(64) NOT NULL, 
    csrf_hash VARCHAR(64) NOT NULL, 
    expires_at DATETIME NOT NULL, 
    revoked BOOL NOT NULL, 
    agent VARCHAR(255) NOT NULL, 
    created_at DATETIME NOT NULL, 
    CONSTRAINT pk_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id), 
    CONSTRAINT uq_sessions_refresh_hash UNIQUE (refresh_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE INDEX ix_sessions_user_id ON sessions (user_id);

CREATE TABLE password_resets (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    user_id INTEGER NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    expires_at DATETIME NOT NULL, 
    used BOOL NOT NULL, 
    CONSTRAINT pk_password_resets PRIMARY KEY (id), 
    CONSTRAINT fk_password_resets_user_id_users FOREIGN KEY(user_id) REFERENCES users (id), 
    CONSTRAINT uq_password_resets_token_hash UNIQUE (token_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE INDEX ix_password_resets_user_id ON password_resets (user_id);

CREATE TABLE role_permissions (
    workshop_id INTEGER NOT NULL, 
    `role` VARCHAR(32) NOT NULL, 
    permission VARCHAR(64) NOT NULL, 
    CONSTRAINT pk_role_permissions PRIMARY KEY (workshop_id, `role`, permission), 
    CONSTRAINT fk_role_permissions_workshop_id_workshops FOREIGN KEY(workshop_id) REFERENCES workshops (id), 
    CONSTRAINT fk_role_permissions_role_roles FOREIGN KEY(`role`) REFERENCES roles (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE audit_events (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    workshop_id INTEGER, 
    actor_id INTEGER, 
    action VARCHAR(64) NOT NULL, 
    target VARCHAR(120) NOT NULL, 
    created_at DATETIME NOT NULL, 
    CONSTRAINT pk_audit_events PRIMARY KEY (id), 
    CONSTRAINT fk_audit_events_workshop_id_workshops FOREIGN KEY(workshop_id) REFERENCES workshops (id), 
    CONSTRAINT fk_audit_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE rate_buckets (
    `key` VARCHAR(64) NOT NULL, 
    hits INTEGER NOT NULL, 
    expires_at DATETIME NOT NULL, 
    CONSTRAINT pk_rate_buckets PRIMARY KEY (`key`)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

INSERT INTO alembic_version (version_num) VALUES ('0001_m01');

