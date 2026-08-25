# Copy this file to scripts/secrets.sh (which is gitignored) and fill in your keys.
# Everything here is optional — the app runs without keys, just with less coverage.
#
#   cp scripts/secrets.example.sh scripts/secrets.sh
#   # then edit scripts/secrets.sh

# Adzuna aggregator — FREE at https://developer.adzuna.com
# Pulls matching roles from EVERY employer, not just the companies in companies.yaml.
# This is what makes it find the full set of DC roles. Highly recommended.
# export ADZUNA_APP_ID="your_app_id"
# export ADZUNA_APP_KEY="your_app_key"

# Anthropic — https://console.anthropic.com
# Enables the LLM precision filter (e.g. rejects PM roles that quietly require
# prior PM experience). Optional.
# export ANTHROPIC_API_KEY="sk-ant-..."
