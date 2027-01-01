-- 0003: the app's own login (models/login.py). Tokens are stored as SHA-256 hashes.
CREATE TABLE credentials (
	"profileId" VARCHAR NOT NULL, 
	"passwordHash" VARCHAR NOT NULL, 
	"updatedAt" DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	PRIMARY KEY ("profileId"), 
	FOREIGN KEY("profileId") REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE TABLE password_links (
	"profileId" VARCHAR NOT NULL, 
	"tokenHash" VARCHAR NOT NULL, 
	"expiresAt" DATETIME NOT NULL, 
	PRIMARY KEY ("profileId"), 
	FOREIGN KEY("profileId") REFERENCES profiles (id) ON DELETE CASCADE, 
	UNIQUE ("tokenHash")
);

CREATE TABLE sessions (
	"tokenHash" VARCHAR NOT NULL, 
	"profileId" VARCHAR NOT NULL, 
	"expiresAt" DATETIME NOT NULL, 
	"createdAt" DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	PRIMARY KEY ("tokenHash"), 
	FOREIGN KEY("profileId") REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX "sessions_profileId_idx" ON sessions ("profileId");
