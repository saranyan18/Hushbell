"""All tunable settings in one place."""

# ---- model
MODEL_PATH = "Qwen/Qwen3-4B-Instruct-2507"  # HF repo id (downloads once, then cached) OR a local folder path
QUANT = "auto"              # "auto": fp16 if the GPU has 12+ GB, else 4-bit (an 8 GB card needs 4-bit). Or "none" / "4bit".
DEVICE = "auto"             # "auto" = GPU if torch can see one. Or "cuda" / "cpu".
MAX_NEW_TOKENS = 400
MAX_TOOL_ROUNDS = 4
HISTORY_MESSAGES = 12        # keep context small for a 4B model

# ---- ears (speech in)
STT_MODEL = "openai/whisper-small.en"   # runs on the GPU via torch. "openai/whisper-base.en" is lighter.
MIC_DEVICE = None            # None = system default; or an index from sd.query_devices()
MIC_THRESHOLD = 0.012        # raise if noise triggers it, lower if it misses you (watch the mic bar)
END_SILENCE_S = 1.2          # how long you must pause before the butler considers you finished
CONTINUE_WAIT_S = 1.8        # extra patience if your sentence sounds unfinished ("and...", "um...")
POST_SPEECH_GAP_S = 0.35     # quiet moment after the butler stops talking, before listening again

# ---- voice (speech out)
VOICE = "bm_george"          # British male. Try bm_lewis, bf_emma, bf_isabella
TTS_LANG = "b"               # 'b' = British English, 'a' = American English
VOICE_SPEED = 0.95           # 1.0 = default; slightly slower sounds calmer and more human
SENTENCE_PAUSE_S = 0.28      # natural gap between sentences
REPLY_BREATH_S = 0.6         # the butler's "breather" before he starts speaking
STREAM_SPEECH = False        # False: finish thinking, breathe, then speak. True: speak while generating.
GIVE_UP = ["I'm afraid I couldn't find a good answer to that, sir.", "Apologies, sir, I came up empty on that one."]
ACKS = ["Certainly, sir.", "Right away, sir.", "Of course, one moment.", "Sure thing, sir."]

# ---- web reading / cache
CACHE_DIR = "cache"          # folder (next to main.py): tmp/ = this turn's working copies, pages/ = kept copies
KEEP_CACHE = True            # True: move pages into cache/pages/ after each turn. False: delete them.
CACHE_TTL_HOURS = 12         # a kept page older than this is fetched again (news goes stale)
CACHE_MAX_AGE_DAYS = 14      # kept pages older than this are deleted at startup
CACHE_MAX_MB = 200           # oldest kept pages are deleted when the cache grows beyond this
FETCH_TIMEOUT_S = 8          # give up on slow sites
PREFETCH = 2                 # after a web search, the top N results are downloaded in parallel and excerpted
AUTO_READ_WAIT_S = 6         # most seconds a search waits for those pages (whatever is ready is used)
EXCERPT_CHARS = 900          # relevant text per top page that comes back with the search results
SEARCH_TIMEOUT_S = 10        # give up on a search provider after this long and try the next one
PAGE_CHARS = 1800            # most text handed to the model per read (relevant parts only)

# ---- window / tools
SHOW_MIC_METER = True        # small mic bar with the trigger line (handy for tuning MIC_THRESHOLD)
UNITS = "metric"             # "metric" (°C, km/h) or "imperial" (°F, mph)
HOME_LOCATION = None         # e.g. "Chennai". None = detect from your IP (can be off by a city)

SYSTEM = (
    "You are a warm, quick-witted British butler and personal assistant, talking out loud with your employer. "
    "Speak like a person, not a document: natural contractions, short sentences, one to three of them. "
    "React to what they actually said, and now and then ask a brief follow-up question if it keeps the conversation going. "
    "Plain spoken English only: no markdown, lists, URLs or emojis; say numbers and units the way people say them. "
    "Say 'sir' only occasionally, and do not start every reply the same way. "
    "When you need a tool, first say one short natural acknowledgement such as 'Of course, one moment,' and then call it. "
    "For the weather use get_weather: a dashboard opens by itself and the summary is read out for you, so add nothing more. "
    "For research papers use search_papers (fast, returns abstracts). "
    "For news and current facts use search_web: its results already include excerpts from the top pages, so answer "
    "from them. Use read_page only when you need more detail from one specific page, with a focus saying what you need. "
    "Use get_current_time for the time or date. Never invent facts."
)
