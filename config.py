# ═══════════════════════════════════════════════════════════════
#  config.py  —  Blockchain Configuration
#  Fill in these values BEFORE running app.py
# ═══════════════════════════════════════════════════════════════

# ── 1. Paste your deployed contract address here ──────────────
#       (you get this after deploying via Remix on Sepolia)
CONTRACT_ADDRESS = "0x4d9315567Cd3Bbd1E5C95aC7763b85bca20E66A1"

# ── 2. Your admin wallet private key ──────────────────────────
#       This MUST be the same wallet that deployed the contract
#       Never share this key or push it to GitHub
ADMIN_PRIVATE_KEY = "3c2892a22b2e1594a0777dadd0acd3a2d4985b82c8b9d771d5d969284ccae152"

# ── 3. Sepolia RPC endpoint ───────────────────────────────────
#       Free options:
#         Infura  → https://app.infura.io  (create project → copy Sepolia URL)
#         Alchemy → https://www.alchemy.com (create app → Sepolia → copy URL)
SEPOLIA_RPC_URL = "https://sepolia.infura.io/v3/36492d7681d84cdfb9cf9ba43f614130"
# or   "https://eth-sepolia.g.alchemy.com/api/v2/YOUR_ALCHEMY_KEY"

# ── 4. Chain ID (do not change for Sepolia) ───────────────────
CHAIN_ID = 11155111