#!/bin/sh
# Run on exam-db after PostgreSQL is installed.
# The password and the pod address range are passed in, not stored here.
#
#   sudo POSTGRES_PASSWORD='...' POD_CIDR='10.x.0.0/14' sh setup-postgres.sh
set -eu
if [ -z "${POSTGRES_PASSWORD:-}" ] || [ -z "${POD_CIDR:-}" ]; then
  echo "POSTGRES_PASSWORD and POD_CIDR are required" >&2
  exit 1
fi
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='exam'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE USER exam WITH PASSWORD '${POSTGRES_PASSWORD}';"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='exam'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE DATABASE exam OWNER exam;"
PGCONF=$(sudo -u postgres psql -tAc "SHOW config_file")
PGHBA=$(sudo -u postgres psql -tAc "SHOW hba_file")
sudo sed -i "s/^#\\?listen_addresses.*/listen_addresses = '*'/" "$PGCONF"
sudo grep -q "$POD_CIDR" "$PGHBA" || echo "host exam exam ${POD_CIDR} scram-sha-256" | sudo tee -a "$PGHBA" >/dev/null
sudo grep -q "10.128.0.0/20" "$PGHBA" || echo "host exam exam 10.128.0.0/20 scram-sha-256" | sudo tee -a "$PGHBA" >/dev/null
sudo systemctl restart postgresql
echo "PostgreSQL is listening for the exam user on the private network."
