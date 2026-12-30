# PostgreSQL + pgvector Setup

## Schritt 1: Postgres installieren

1. Download: https://www.postgresql.org/download/windows/
2. Wähle **PostgreSQL 16** (oder neuer)
3. Installiere mit **Default-Settings** (Port 5432, Locale C)
4. **WICHTIG**: Merke dir das Passwort für den `postgres`-User!
5. Notiere auch den **Port** (Default: 5432)

## Schritt 2: pgvector installieren (Pre-built Binary)

Da Stack Builder pgvector nicht in der "Spatial Extensions" hat (es ist eine AI-Extension, nicht Geo), installieren wir es manuell:

**Download**: https://github.com/andreiramani/pgvector_pgsql_windows/releases
- Klicke auf: **"pgvector v0.8.6 for PostgreSQL 18, Microsoft Windows"**
- Lade das ZIP-Asset herunter
- Entpacke die ZIP

**PowerShell als Admin**:
```powershell
$pgPath = "C:\Program Files\PostgreSQL\18"
$extractDir = "$env:USERPROFILE\Downloads\pgvector-0.8.6-pg18"  # ggf. anpassen

Copy-Item "$extractDir\vector.dll" -Destination "$pgPath\lib\" -Force
Copy-Item "$extractDir\vector.control" -Destination "$pgPath\share\extension\" -Force
Copy-Item "$extractDir\vector.sql" -Destination "$pgPath\share\extension\" -Force
```

## Schritt 3: Extension aktivieren

```powershell
# PowerShell als Administrator
psql -U postgres
# Passwort eingeben (das was du bei Installation gewählt hast)
```

```sql
-- Im psql Prompt:
CREATE EXTENSION vector;
\dx  -- Sollte "vector" zeigen
\q   -- Beenden
```

## Schritt 4: Datenbank für Mem0 erstellen

```sql
psql -U postgres
CREATE DATABASE mem0;
\c mem0
CREATE EXTENSION vector;
\q
```

## Schritt 5: Testen

```powershell
psql -U postgres -d mem0 -c "SELECT * FROM pg_extension WHERE extname = 'vector';"
```

Erwartete Ausgabe:
```
 extname | extowner | extnamespace | extrelocatable | extversion | extconfig | extcondition
---------+----------+--------------+----------------+------------+-----------+--------------
 vector  |       10 |         2200 | f              | 0.7.x      |           |
```

## Schritt 6: Sag mir Bescheid

- ✅ Funktioniert? → weiter zu Schritt 4 (Mem0 installieren)
- ❌ Fehler? → was siehst du genau?

## Nützliche Verbindungs-Daten für später

- **Host**: localhost
- **Port**: 5432
- **Database**: mem0
- **User**: postgres
- **Password**: (dein gewähltes)
- **Connection-String**: `postgresql://postgres:<DEIN-PASSWORT>@localhost:5432/mem0`
