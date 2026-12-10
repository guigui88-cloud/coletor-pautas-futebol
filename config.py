"""Configurações do Coletor Diário de Pautas de Futebol (0 tokens de IA)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

HISTORY_FILE = DATA_DIR / "historico.json"
MATCH_CACHE_FILE = DATA_DIR / "match_cache.json"
DOSSIER_FILE = OUTPUT_DIR / "dossie_hoje.md"

# Janela de jogos para o Bloco 2, 3 e 4
DAYS_BACK = 2
DAYS_AHEAD = 5

# Quantos times de destaque minerar em profundidade para o Bloco 4 (Coincidências)
MAX_TEAMS_TO_MINE = 10
# Máximo de jogos finalizados por time para baixar súmulas/escalações na temporada
MAX_MATCHES_PER_TEAM = 22
# Quantos dias manter no histórico anti-repetição
HISTORY_TTL_DAYS = 45

# Competições monitoradas via API pública JSON da ESPN (sem API key)
ESPN_LEAGUES = [
    {"slug": "bra.1", "name": "Brasileirão Série A", "priority": 10},
    {"slug": "bra.copa_do_brazil", "name": "Copa do Brasil", "priority": 10},
    {"slug": "conmebol.libertadores", "name": "Copa Libertadores", "priority": 10},
    {"slug": "conmebol.sudamericana", "name": "Copa Sul-Americana", "priority": 7},
    {"slug": "uefa.champions", "name": "UEFA Champions League", "priority": 10},
    {"slug": "eng.1", "name": "Premier League", "priority": 8},
    {"slug": "esp.1", "name": "La Liga", "priority": 8},
    {"slug": "ita.1", "name": "Serie A (Itália)", "priority": 7},
    {"slug": "ger.1", "name": "Bundesliga", "priority": 7},
    {"slug": "fra.1", "name": "Ligue 1", "priority": 6},
    {"slug": "fifa.world", "name": "Copa do Mundo", "priority": 10},
    {"slug": "fifa.cwc", "name": "Copa Intercontinental / Mundial de Clubes", "priority": 10},
    {"slug": "fifa.worldq.conmebol", "name": "Eliminatórias Sul-Americanas", "priority": 9},
    {"slug": "fifa.friendly", "name": "Amistosos Internacionais", "priority": 5},
]

# Clubes de grande apelo de audiência (critério neutro: grandes do Brasil, América do Sul e Europa)
# Usado apenas para priorizar quais jogos/times vão para a mineração profunda do Bloco 4
FEATURED_TEAMS_KEYWORDS = [
    # Brasil
    "flamengo", "palmeiras", "corinthians", "sao paulo", "são paulo", "santos",
    "botafogo", "fluminense", "vasco", "atletico mineiro", "atlético-mg", "atletico-mg",
    "cruzeiro", "gremio", "grêmio", "internacional", "bahia", "fortaleza",
    "athletico", "coritiba", "bragantino",
    # América do Sul / Seleções
    "boca juniors", "river plate", "penarol", "peñarol", "nacional", "racing",
    "brazil", "brasil", "argentina", "france", "frança", "spain", "espanha",
    "england", "inglaterra", "portugal", "germany", "alemanha", "italy", "itália",
    # Europa
    "real madrid", "barcelona", "atletico madrid", "atlético de madrid",
    "manchester city", "liverpool", "arsenal", "chelsea", "manchester united", "tottenham",
    "bayern", "borussia dortmund", "bayer leverkusen",
    "paris saint-germain", "psg",
    "inter milan", "internazionale", "ac milan", "milan", "juventus", "napoli", "roma",
    "benfica", "porto", "sporting", "ajax",
]

# Feeds RSS diretos dos principais portais esportivos (URLs curtas e confiáveis)
DIRECT_RSS_FEEDS = [
    {"name": "ge.globo", "url": "https://ge.globo.com/rss/ge/futebol/", "category": "trending"},
    {"name": "ESPN Brasil", "url": "https://www.espn.com.br/espn/rss/futebol/news", "category": "trending"},
    {"name": "UOL Esporte", "url": "https://rss.uol.com.br/feed/esporte.xml", "category": "trending"},
    {"name": "Trivela", "url": "https://trivela.com.br/feed/", "category": "stories"},
    {"name": "BBC Sport", "url": "https://feeds.bbci.co.uk/sport/football/rss.xml", "category": "intl"},
    {"name": "The Guardian", "url": "https://www.theguardian.com/football/rss", "category": "intl"},
    {"name": "Lance!", "url": "https://news.google.com/rss/search?q=site:lance.com.br+futebol+when:2d&hl=pt-BR&gl=BR&ceid=BR:pt-419", "category": "trending"},
    {"name": "O Globo", "url": "https://news.google.com/rss/search?q=site:oglobo.globo.com+futebol+when:2d&hl=pt-BR&gl=BR&ceid=BR:pt-419", "category": "trending"},
]

# Queries de Google News RSS para Números Quentes / Recordes / Tabus (Bloco 3 - PT-BR)
STATS_NEWS_QUERIES = [
    '(recorde OR "marca histórica" OR tabu OR invencibilidade) futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:lance.com.br) when:4d',
    '("quebrou o recorde" OR "igualou" OR "maior sequência" OR "nunca perdeu") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br) when:5d',
]

# Queries de estatísticas internacionais (Opta, Squawka, FBref, Transfermarkt) para Bloco 3
INTL_STATS_QUERIES = [
    '(Opta OR Squawka OR Transfermarkt OR FBref) (record OR streak OR "first time" OR "since") (football OR soccer OR "Champions League" OR "Premier League" OR "La Liga") when:4d',
]

# Queries rotativas para Bloco 1 (História curiosa / inusitada)
CURIOUS_STORY_QUERIES = [
    '("história curiosa" OR "inusitado" OR "bizarro" OR "inacreditável") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:trivela.com.br) when:30d',
    '("bastidores" OR "poucos sabem" OR "emocionante" OR "curiosidade") futebol (site:ge.globo.com OR site:espn.com.br OR site:trivela.com.br OR site:oglobo.globo.com) when:30d',
    '("relembre" OR "a história de" OR "como um" OR "virada histórica") futebol (site:ge.globo.com OR site:espn.com.br OR site:trivela.com.br) when:60d',
    '("goleiro" OR "árbitro" OR "torcedor" OR "estádio") ("história" OR "curioso" OR "bizarro") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br) when:90d',
]

# Queries rotativas para Bloco 5A (Evergreen: Efeito Borboleta)
BUTTERFLY_EFFECT_QUERIES = [
    '("quase jogou" OR "quase assinou" OR "quase fechou" OR "transferência melou") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:trivela.com.br)',
    '("reprovado em teste" OR "dispensado na base" OR "quase desistiu" OR "por acaso") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:trivela.com.br)',
    '("efeito borboleta" OR "mudou a história" OR "lesão mudou" OR "decisão mudou") futebol (site:ge.globo.com OR site:espn.com.br OR site:trivela.com.br OR site:oglobo.globo.com)',
    '("fax" OR "voo perdido" OR "por minutos" OR "recusou proposta" OR "troca que mudou") futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:trivela.com.br)',
]

# Queries rotativas para Bloco 5B (Evergreen: História curiosa de jogador)
PLAYER_STORY_QUERIES = [
    '("antes da fama" OR "trabalhava como" OR "passou fome" OR "história de superação") jogador futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br)',
    '("sumiu do futebol" OR "virou" OR "largou o futebol" OR "vida dupla") ex-jogador futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br OR site:trivela.com.br)',
    '("história" OR "causo" OR "episódio" OR "segredo") (Copa do Mundo OR Libertadores OR Champions) jogador (site:ge.globo.com OR site:espn.com.br OR site:trivela.com.br)',
    '("camisa" OR "apelido" OR "comemoração" OR "promessa") ("origem" OR "história") jogador futebol (site:ge.globo.com OR site:espn.com.br OR site:uol.com.br)',
]

# Canais do YouTube (RSS oficial gratuito, sem API key) para sentir o pulso do que está bombando no vídeo
YOUTUBE_CHANNELS = [
    {"name": "ge", "channel_id": "UCgCKagVhzVmDLhtR_P6fBqw"},
    {"name": "ESPN Brasil", "channel_id": "UCw5-xj3AKqEvanTpzFqMMag"},
    {"name": "TNT Sports Brasil", "channel_id": "UC7jK4_oA9T6z8G5xQ3zQ9jQ"},
]

# Subreddits para histórias, curiosidades e posts [Opta]/[Squawka]/[StatMuse]
REDDIT_FEEDS = [
    {"name": "r/futebol", "url": "https://www.reddit.com/r/futebol/top/.json?t=week&limit=25"},
    {"name": "r/soccer", "url": "https://www.reddit.com/r/soccer/top/.json?t=week&limit=40"},
]

# Palavras-chave para filtrar posts de esportes gerais (ex.: UOL Esporte) só para futebol
FOOTBALL_KEYWORDS = [
    "futebol", "gol", "gols", "campeonato", "brasileirão", "brasileirao", "libertadores",
    "copa do brasil", "sul-americana", "champions", "premier league", "la liga",
    "serie a", "bundesliga", "ligue 1", "seleção", "selecao", "fifa", "cbf", "conmebol",
    "uefa", "técnico", "treinador", "atacante", "goleiro", "zagueiro", "meia", "volante",
    "pênalti", "penalti", "var", "clássico", "classico", "estádio", "estadio", "torcida",
    "flamengo", "palmeiras", "corinthians", "são paulo", "santos", "botafogo", "fluminense",
    "vasco", "atlético", "cruzeiro", "grêmio", "internacional", "bahia", "fortaleza",
    "athletico", "coritiba", "real madrid", "barcelona", "manchester", "liverpool",
    "arsenal", "chelsea", "bayern", "psg", "milan", "inter", "juventus", "messi",
    "cristiano", "ronaldo", "neymar", "vini", "vinicius", "mbappé", "mbappe", "haaland",
    "yamal", "endrick", "estêvão", "estevao", "rodrygo", "raphinha", "ancelotti",
    "mundial", "intercontinental", "copa", "jogador", "jogadores", "clube", "clubes",
    "bola de ouro", "chuteira", "camisa 10", "maradona", "pelé", "pele", "romário",
    "ronaldinho", "zidane", "kaka", "kaká", "di maria", "eto'o", "cássio", "cassio",
]

# Termos de outros assuntos/esportes que devem ser descartados mesmo quando vêm em buscas amplas
NON_FOOTBALL_BLOCKLIST = [
    "bicheiro", "jogo do bicho", "jiu-jitsu", "jiu jitsu", "ufc", "mma", "boxe",
    "nba", "basquete", "nfl", "beisebol", "vôlei", "volei", "tênis", "tenis",
    "fórmula 1", "formula 1", "motogp", "surfe", "skate", "natação", "natacao",
    "prédios mais altos", "senna tower", "dexter", "novela", "bbb", "big brother",
    "prisão perpétua", "atentados contra bicheiros",
]
