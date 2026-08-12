from datetime import datetime, timedelta
import io
import os
import sqlite3
import time
import pandas as pd
import streamlit as st

CURRENT_VERSION = "v1.6.1"
CHANGELOG = {
    "v1.6.1": [
        (
            "🔥 Restored dedicated Warm-ups & Mobility routines to the global"
            " exercise configuration and reference guide."
        ),
    ],
    "v1.6.0": [
        (
            "🏋️ Updated global exercise library with specialized Home (No"
            " Equipment) and Gym Core & Abs routines based on your latest"
            " specifications."
        ),
        (
            "📖 Added an interactive Exercise Reference Guide inside the Glossary"
            " page."
        ),
    ],
    "v1.5.0": [
        (
            "⚡ Eliminated full-page lag and flickering by migrating to local"
            " Session State DataFrames and expanded @st.fragment isolation."
        ),
        (
            "🚀 Implemented optimistic UI updates for instant workout and"
            " cardio logging feedback."
        ),
    ],
    "v1.4.2": [
        (
            "🐛 Fixed onboarding tour state flow so Next button advances steps"
            " correctly and status persists across logins."
        ),
    ],
    "v1.4.1": [
        (
            "🚀 Added an interactive multi-step New-User Onboarding Tour modal"
            " exclusively for newly registered accounts."
        ),
    ],
    "v1.4.0": [
        (
            "🏋️ Expanded global exercise configuration with the complete upper"
            " and lower body exercise library categorized across chest, back,"
            " shoulders, arms, quads, hamstrings, glutes, and calves."
        ),
    ],
    "v1.3.9": [
        (
            "🏗️ Streamlined routine presets to exclusively feature Upper A/B and"
            " Lower A/B splits, removing standalone Push/Pull days."
        ),
    ],
    "v1.3.8": [
        "🐛 Fixed NameError by standardizing ROUTINE_EXERCISES_MAP naming across all scopes.",
        (
            "🏗️ Updated routine split presets to include Upper Push / Upper Pull"
            " options."
        ),
    ],
    "v1.3.7": [
        (
            "🏗️ Refactored routine and exercise mappings into a clean global"
            " configuration with a dynamic master exercise pool."
        ),
    ],
    "v1.3.6": [
        (
            "⏱️ Fixed the Gym-Floor Rest Timer stop/clear functionality by"
            " migrating to a non-blocking rerun loop."
        ),
    ],
    "v1.3.5": [
        (
            "⏱️ Upgraded the Gym-Floor Rest Timer to a live, ticking countdown"
            " widget with an animated progress bar."
        ),
        (
            "🧠 Added Advanced Analytics & 1RM Calculator using Epley's formula"
            " for core lifts."
        ),
        (
            "📈 Integrated Linear Trend Forecasting to project milestone"
            " achievement dates."
        ),
    ],
    "v1.3.4": [
        "🐛 Fixed string quote mismatch in date formatting string literal.",
        (
            "⏱️ Added an embedded gym-floor Rest Timer widget right inside the"
            " logger view."
        ),
    ],
    "v1.3.3": [
        "👥 Added Registered User Profiles tracking table back to the Admin Dashboard.",
        "✏️ Full Edit & Update support maintained for strength workouts and cardio.",
    ],
    "v1.3.2": [
        "✏️ Added full Edit & Update support for strength and cardio sessions.",
        (
            "⚡ Implemented st.fragment isolation on the logger form to eliminate"
            " page dimming."
        ),
    ],
    "v1.3.1": [
        "🔐 Enhanced multi-user secure auth and cloud db sync.",
        "📊 Added direct Excel backup export for raw training data.",
    ],
}

# --- GLOBAL ROUTINE & EXERCISE CONFIGURATION ---
ROUTINE_EXERCISES_MAP = {
    "Warm-ups & Mobility": [
        "Dynamic Arm Circles",
        "Leg Swings",
        "Cat-Cow Stretch",
        "World's Greatest Stretch",
        "Band Pull-Aparts",
        "Inchworms",
        "Bodyweight Squats",
    ],
    "Upper A (Push Focus)": [
        "Barbell Bench Press",
        "Chest Press Machine",
        "Dumbbell Flyes",
        "Cable Crossover",
        "Overhead Barbell Press",
        "Shoulder Press Machine",
        "Dumbbell Lateral Raises",
        "Cable Face Pulls",
        "Barbell Tricep Extension (Skull Crusher)",
        "Tricep Cable Pushdown",
        "Tricep Dip",
    ],
    "Upper B (Pull Focus)": [
        "Pull-ups / Chin-ups",
        "Barbell Deadlift",
        "Dumbbell One-Arm Row",
        "Lat Pulldown Machine",
        "Seated Cable Row",
        "Dumbbell Bicep Curls",
        "Bicep Curl Machine",
    ],
    "Lower A (Quad & Posterior Chain)": [
        "Barbell Back Squat",
        "Dumbbell Goblet Squat",
        "Leg Press Machine",
        "Leg Extension Machine",
        "Romanian Deadlift",
        "Seated or Lying Leg Curl Machine",
        "Glute-Ham Raise",
        "Standing Barbell Calf Raise",
        "Seated Calf Raise Machine",
    ],
    "Lower B (Glute & Hamstring Focus)": [
        "Barbell Hip Thrust",
        "Dumbbell Bulgarian Split Squat",
        "Romanian Deadlift",
        "Seated or Lying Leg Curl Machine",
        "Cable Kickbacks",
        "Barbell Back Squat",
        "Glute Bridge",
        "Seated Calf Raise Machine",
    ],
    "Core & Abs (Gym & Equipment)": [
        "Hanging Leg Raises",
        "Cable Woodchoppers",
        "Ab Wheel Rollout",
        "Weighted Decline Crunches",
        "Pallof Press",
        "Abdominal Crunch Machines",
        "Cable Crunches",
    ],
    "Home Workouts (No Equipment)": [
        "Plank",
        "Crunches",
        "Bicycle Crunches",
        "Russian Twists",
        "Leg Raises",
        "Mountain Climbers",
        "Push-ups",
        "Pike Push-ups",
        "Tricep Dip",
        "Dumbbell Goblet Squat",
        "Bodyweight Lunges",
        "Glute Bridge",
    ],
}

MASTER_EXERCISE_POOL = sorted(
    list(set([ex for ex_list in ROUTINE_EXERCISES_MAP.values() for ex in ex_list]))
)

try:
    import libsql

    db_url = st.secrets["TURSO_DATABASE_URL"]
    auth_token = st.secrets["TURSO_AUTH_TOKEN"]
    DB_MODE = "cloud"
except Exception:
    DB_FILE = "workout_master.db"
    DB_MODE = "local"


@st.cache_resource
def get_db_connection():
    if DB_MODE == "cloud":
        return libsql.connect(database=db_url, auth_token=auth_token)
    else:
        return sqlite3.connect(DB_FILE, check_same_thread=False)


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            date TEXT,
            routine TEXT,
            exercise TEXT,
            sets INTEGER,
            reps INTEGER,
            weight TEXT,
            total_volume TEXT,
            rpe REAL
        )
    """)
    cursor.execute("PRAGMA table_info(workouts)")
    workout_cols = [col[1] for col in cursor.fetchall()]
    if "username" not in workout_cols:
        cursor.execute("ALTER TABLE workouts ADD COLUMN username TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cardio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            date TEXT,
            activity TEXT,
            distance REAL,
            duration INTEGER,
            avg_hr INTEGER,
            pace TEXT
        )
    """)
    cursor.execute("PRAGMA table_info(cardio)")
    cardio_cols = [col[1] for col in cursor.fetchall()]
    if "username" not in cardio_cols:
        cursor.execute("ALTER TABLE cardio ADD COLUMN username TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            time TEXT,
            tester_name TEXT,
            rating INTEGER,
            category TEXT,
            message TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS body_weight (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            date TEXT,
            body_weight REAL,
            notes TEXT
        )
    """)
    cursor.execute("PRAGMA table_info(body_weight)")
    bw_cols = [col[1] for col in cursor.fetchall()]
    if "username" not in bw_cols:
        cursor.execute("ALTER TABLE body_weight ADD COLUMN username TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            username TEXT PRIMARY KEY,
            password TEXT,
            body_weight REAL,
            gender TEXT,
            age INTEGER,
            height REAL,
            goal TEXT,
            target_bw REAL,
            target_bf REAL,
            last_seen_version TEXT,
            has_seen_onboarding INTEGER
        )
    """)
    cursor.execute("PRAGMA table_info(profiles)")
    profile_cols = [col[1] for col in cursor.fetchall()]
    if "password" not in profile_cols:
        cursor.execute("ALTER TABLE profiles ADD COLUMN password TEXT")
    if "goal" not in profile_cols:
        cursor.execute(
            "ALTER TABLE profiles ADD COLUMN goal TEXT DEFAULT 'Body Recomposition'"
        )
    if "target_bw" not in profile_cols:
        cursor.execute("ALTER TABLE profiles ADD COLUMN target_bw REAL DEFAULT 85.0")
    if "target_bf" not in profile_cols:
        cursor.execute("ALTER TABLE profiles ADD COLUMN target_bf REAL DEFAULT 22.0")
    if "last_seen_version" not in profile_cols:
        cursor.execute(
            "ALTER TABLE profiles ADD COLUMN last_seen_version TEXT DEFAULT 'v1.0.0'"
        )
    if "has_seen_onboarding" not in profile_cols:
        cursor.execute(
            "ALTER TABLE profiles ADD COLUMN has_seen_onboarding INTEGER DEFAULT 1"
        )

    cursor.execute("""
        INSERT OR IGNORE INTO profiles (username, password, body_weight, gender, age, height, goal, target_bw, target_bf, last_seen_version, has_seen_onboarding)
        VALUES ('Modiri', '2026', 88.0, 'Male', 25, 178.0, 'Body Recomposition (Fat Loss & Muscle Gain)', 85.0, 22.0, 'v1.0.0', 1)
    """)

    conn.commit()


init_db()


def load_user_data_to_state(username):
    conn = get_db_connection()
    df_w = pd.read_sql_query(
        "SELECT id, date AS Date, routine AS 'Routine / Focus', exercise AS Exercise, sets AS Sets, reps AS Reps, weight AS 'Weight (kg)', total_volume AS 'Total Volume (kg)', rpe AS 'RPE (1-10)' FROM workouts WHERE username = ? ORDER BY id DESC",
        conn,
        params=(username,),
    )
    df_c = pd.read_sql_query(
        "SELECT id, date AS Date, activity AS Activity, distance AS 'Distance (km)', duration AS 'Duration (mins)', avg_hr AS 'Avg HR (bpm)', pace AS Pace FROM cardio WHERE username = ? ORDER BY id DESC",
        conn,
        params=(username,),
    )
    df_bw = pd.read_sql_query(
        "SELECT id, date AS Date, body_weight AS 'Body Weight (kg)', notes AS Notes FROM body_weight WHERE username = ? ORDER BY date ASC",
        conn,
        params=(username,),
    )
    st.session_state.workouts_df = df_w
    st.session_state.cardio_df = df_c
    st.session_state.bw_df = df_bw


def load_profile(username):
    conn = get_db_connection()
    try:
        df = pd.read_sql_query(
            "SELECT body_weight, gender, age, height, goal, target_bw, target_bf, last_seen_version, has_seen_onboarding FROM profiles WHERE username = ?",
            conn,
            params=(username,),
        )
        if not df.empty:
            return {
                "body_weight": float(df["body_weight"].iloc[0]),
                "gender": df["gender"].iloc[0],
                "age": int(df["age"].iloc[0]),
                "height": float(df["height"].iloc[0]),
                "goal": (
                    df["goal"].iloc[0]
                    if pd.notna(df["goal"].iloc[0])
                    else "Body Recomposition"
                ),
                "target_bw": (
                    float(df["target_bw"].iloc[0])
                    if pd.notna(df["target_bw"].iloc[0])
                    else 85.0
                ),
                "target_bf": (
                    float(df["target_bf"].iloc[0])
                    if pd.notna(df["target_bf"].iloc[0])
                    else 22.0
                ),
                "last_seen_version": (
                    df["last_seen_version"].iloc[0]
                    if pd.notna(df["last_seen_version"].iloc[0])
                    else "v1.0.0"
                ),
                "has_seen_onboarding": (
                    int(df["has_seen_onboarding"].iloc[0])
                    if pd.notna(df["has_seen_onboarding"].iloc[0])
                    else 1
                ),
            }
    except Exception:
        pass
    return {
        "body_weight": 75.0,
        "gender": "Male",
        "age": 25,
        "height": 175.0,
        "goal": "Body Recomposition (Fat Loss & Muscle Gain)",
        "target_bw": 85.0,
        "target_bf": 22.0,
        "last_seen_version": "v1.0.0",
        "has_seen_onboarding": 1,
    }


def save_profile_db(username, profile_data):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE profiles 
        SET body_weight = ?, gender = ?, age = ?, height = ?, goal = ?, target_bw = ?, target_bf = ?, last_seen_version = ?, has_seen_onboarding = ?
        WHERE username = ?
    """,
        (
            profile_data["body_weight"],
            profile_data["gender"],
            profile_data["age"],
            profile_data["height"],
            profile_data["goal"],
            profile_data["target_bw"],
            profile_data["target_bf"],
            profile_data["last_seen_version"],
            profile_data["has_seen_onboarding"],
            username,
        ),
    )
    conn.commit()


if "username" not in st.session_state:
    st.session_state.username = None
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "whats_new_shown" not in st.session_state:
    st.session_state.whats_new_shown = False
if "onboarding_step" not in st.session_state:
    st.session_state.onboarding_step = 1
if "rest_timer_seconds" not in st.session_state:
    st.session_state.rest_timer_seconds = 0
if "rest_timer_total" not in st.session_state:
    st.session_state.rest_timer_total = 0
if "workouts_df" not in st.session_state:
    st.session_state.workouts_df = pd.DataFrame()
if "cardio_df" not in st.session_state:
    st.session_state.cardio_df = pd.DataFrame()
if "bw_df" not in st.session_state:
    st.session_state.bw_df = pd.DataFrame()

if st.session_state.logged_in and st.session_state.username:
    if (
        "current_loaded_user" not in st.session_state
        or st.session_state.current_loaded_user != st.session_state.username
    ):
        p_data = load_profile(st.session_state.username)
        st.session_state.body_weight = p_data.get("body_weight", 75.0)
        st.session_state.gender = p_data.get("gender", "Male")
        st.session_state.age = p_data.get("age", 25)
        st.session_state.height = p_data.get("height", 175.0)
        st.session_state.goal = p_data.get(
            "goal", "Body Recomposition (Fat Loss & Muscle Gain)"
        )
        st.session_state.target_bw = p_data.get("target_bw", 85.0)
        st.session_state.target_bf = p_data.get("target_bf", 22.0)
        st.session_state.last_seen_version = p_data.get(
            "last_seen_version", "v1.0.0"
        )
        st.session_state.has_seen_onboarding = p_data.get("has_seen_onboarding", 1)
        load_user_data_to_state(st.session_state.username)
        st.session_state.current_loaded_user = st.session_state.username
else:
    if "body_weight" not in st.session_state:
        st.session_state.body_weight = 75.0
    if "gender" not in st.session_state:
        st.session_state.gender = "Male"
    if "age" not in st.session_state:
        st.session_state.age = 25
    if "height" not in st.session_state:
        st.session_state.height = 175.0
    if "goal" not in st.session_state:
        st.session_state.goal = "Body Recomposition (Fat Loss & Muscle Gain)"
    if "target_bw" not in st.session_state:
        st.session_state.target_bw = 85.0
    if "target_bf" not in st.session_state:
        st.session_state.target_bf = 22.0
    if "last_seen_version" not in st.session_state:
        st.session_state.last_seen_version = "v1.0.0"
    if "has_seen_onboarding" not in st.session_state:
        st.session_state.has_seen_onboarding = 1

st.set_page_config(
    page_title="Workout Master Suite", page_icon="💪", layout="centered"
)


@st.dialog(f"📢 What's New in {CURRENT_VERSION}!")
def show_whats_new_dialog():
    st.write(f"New update dropped! Here is what changed in **{CURRENT_VERSION}**:")
    for bullet in CHANGELOG.get(CURRENT_VERSION, ["General performance updates."]):
        st.markdown(f"- {bullet}")

    st.markdown("---")
    if st.button("Got it! Let's Train 🚀", type="primary"):
        st.session_state.last_seen_version = CURRENT_VERSION
        if st.session_state.logged_in and st.session_state.username:
            p_data = load_profile(st.session_state.username)
            p_data["last_seen_version"] = CURRENT_VERSION
            save_profile_db(st.session_state.username, p_data)
        st.rerun()


@st.dialog("🚀 Welcome to Workout Master Suite - Quick Tour")
def show_onboarding_tour_dialog():
    step = st.session_state.get("onboarding_step", 1)

    st.progress(step / 3)
    st.caption(f"Step {step} of 3")

    if step == 1:
        st.markdown("### 👋 Welcome to Your Training HQ!")
        st.write(
            "This app is engineered to track your strength workouts, cardio"
            " sessions, body weight trends, and provide advanced analytics like"
            " 1RM estimation."
        )
        st.info(
            "👉 Let's take a quick 30-second tour to show you around the key"
            " features."
        )

    elif step == 2:
        st.markdown("### 🏋️ Logging Workouts & Rest Timer")
        st.write(
            "• **Routine Presets:** Instantly load Upper A/B, Lower A/B, or Home"
            " Workouts pre-loaded with comprehensive exercise libraries."
        )
        st.write(
            "• **Multi-Weight Blocks:** Log sets across different weight"
            " blocks easily."
        )
        st.write(
            "• **Gym-Floor Rest Timer:** Use the built-in live countdown timer"
            " right inside the logger view between sets."
        )

    elif step == 3:
        st.markdown("### 📈 Analytics, Progress & Backup")
        st.write(
            "• **Advanced Analytics:** Monitor your estimated 1RM using Epley's"
            " formula and view linear trend forecasts for your target weight."
        )
        st.write(
            "• **Sidebar Controls:** Update your profile, track body weight, and"
            " download instant Excel data backups anytime."
        )
        st.success("You are all set to smash your fitness goals! 🚀")

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if step > 1:
            if st.button("⬅️ Previous", use_container_width=True):
                st.session_state.onboarding_step -= 1
                st.rerun()
    with col2:
        if step < 3:
            if st.button("Next ➡️", type="primary", use_container_width=True):
                st.session_state.onboarding_step += 1
                st.rerun()
        else:
            if st.button("Finish Tour 🎉", type="primary", use_container_width=True):
                st.session_state.has_seen_onboarding = 1
                st.session_state.onboarding_step = 1
                if st.session_state.logged_in and st.session_state.username:
                    p_data = load_profile(st.session_state.username)
                    p_data["has_seen_onboarding"] = 1
                    save_profile_db(st.session_state.username, p_data)
                st.rerun()


with st.sidebar:
    st.markdown("### 🔐 Login / Register")

    if not st.session_state.logged_in:
        st.caption("Log in or register to access your personal dashboard.")
        input_username = st.text_input("Username", key="username_input")
        input_password = st.text_input(
            "Password / PIN", type="password", key="password_input"
        )

        if st.button("Login / Register Account"):
            u_clean = input_username.strip()
            p_clean = input_password.strip()

            if not u_clean:
                st.warning("Please enter a valid username.")
            elif not p_clean:
                st.warning("Please enter a password.")
            else:
                try:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute(
                        "SELECT password FROM profiles WHERE username = ?",
                        (u_clean,),
                    )
                    row = cursor.fetchone()

                    if row:
                        stored_password = row[0]
                        if stored_password == p_clean:
                            st.session_state.username = u_clean
                            st.session_state.logged_in = True
                            st.session_state.whats_new_shown = False
                            st.session_state.onboarding_step = 1
                            load_user_data_to_state(u_clean)
                            st.success(f"Welcome back, {u_clean}!")
                            st.rerun()
                        else:
                            st.error("Incorrect password!")
                    else:
                        cursor.execute(
                            """
                            INSERT INTO profiles (username, password, body_weight, gender, age, height, goal, target_bw, target_bf, last_seen_version, has_seen_onboarding)
                            VALUES (?, ?, 75.0, 'Male', 25, 175.0, 'Body Recomposition (Fat Loss & Muscle Gain)', 85.0, 22.0, 'v1.0.0', 0)
                        """,
                            (u_clean, p_clean),
                        )
                        conn.commit()

                        st.session_state.username = u_clean
                        st.session_state.logged_in = True
                        st.session_state.whats_new_shown = False
                        st.session_state.onboarding_step = 1
                        load_user_data_to_state(u_clean)
                        st.success(
                            f"Account created and logged in as {u_clean}!"
                        )
                        st.rerun()
                except Exception as e:
                    st.error(f"Authentication error: {e}")
    else:
        st.success(f"Logged in as: **{st.session_state.username}**")
        if st.button("Log Out"):
            st.session_state.logged_in = False
            st.session_state.username = None
            st.session_state.pop("current_loaded_user", None)
            st.session_state.whats_new_shown = False
            st.session_state.onboarding_step = 1
            st.rerun()

        st.markdown("---")
        st.markdown("### 🧭 Navigation")

        main_category = st.selectbox(
            "Menu Category",
            [
                "📝 Logging & Workouts",
                "📈 Tracking & Analytics",
                "⚙️ System & Info",
            ],
        )

        if main_category == "📝 Logging & Workouts":
            selected_page = st.radio(
                "Select Sub-Page", ["📝 Logger Form", "🎯 Goals & Workout Plan"]
            )
        elif main_category == "📈 Tracking & Analytics":
            selected_page = st.radio(
                "Select Sub-Page",
                ["⚖️ Body Weight Tracker", "📈 Progress & Analytics"],
            )
        else:
            selected_page = st.radio(
                "Select Sub-Page",
                ["📖 Glossary & Feedback", "🔒 Admin Dashboard", "📢 What's New Log"],
            )

        st.markdown("---")
        st.markdown("### ⚙️ Profile")
        st.number_input(
            "Body Weight (kg)",
            min_value=30.0,
            max_value=250.0,
            step=0.5,
            key="body_weight",
        )
        st.selectbox("Gender", ["Male", "Female", "Other"], key="gender")
        st.number_input("Age", min_value=10, max_value=100, key="age")
        st.number_input(
            "Height (cm)", min_value=100.0, max_value=250.0, step=1.0, key="height"
        )

        if st.button("Save Profile"):
            updated_profile = {
                "body_weight": st.session_state.body_weight,
                "gender": st.session_state.gender,
                "age": st.session_state.age,
                "height": st.session_state.height,
                "goal": st.session_state.goal,
                "target_bw": st.session_state.target_bw,
                "target_bf": st.session_state.target_bf,
                "last_seen_version": st.session_state.last_seen_version,
                "has_seen_onboarding": st.session_state.has_seen_onboarding,
            }
            save_profile_db(st.session_state.username, updated_profile)
            st.success("Profile saved and synced!")

        st.markdown("---")
        st.markdown("### 💾 Export")

        try:
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine="openpyxl") as writer:
                st.session_state.workouts_df.to_excel(
                    writer, sheet_name="Workout Log", index=False
                )
                st.session_state.cardio_df.to_excel(
                    writer, sheet_name="Cardio Log", index=False
                )
                st.session_state.bw_df.to_excel(
                    writer, sheet_name="Body Weight Log", index=False
                )
                df_profile_exp = pd.DataFrame(
                    [
                        {
                            "username": st.session_state.username,
                            "body_weight": st.session_state.body_weight,
                            "gender": st.session_state.gender,
                            "age": st.session_state.age,
                            "height": st.session_state.height,
                            "goal": st.session_state.goal,
                            "target_bw": st.session_state.target_bw,
                            "target_bf": st.session_state.target_bf,
                        }
                    ]
                )
                df_profile_exp.to_excel(writer, sheet_name="Profile", index=False)
            excel_data = output.getvalue()

            st.download_button(
                label="📥 Download Excel Backup",
                data=excel_data,
                file_name=f"Workout_Master_{st.session_state.username}_Backup.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        except Exception as e:
            st.error(f"Could not prepare Excel download: {e}")

if not st.session_state.logged_in:
    st.title("💪 Workout Master Suite")
    st.info(
        "👈 **Please log in or create an account using the sidebar to unlock your training suite.**"
    )
    st.stop()

current_user = st.session_state.username

if st.session_state.get("has_seen_onboarding", 1) == 0:
    show_onboarding_tour_dialog()
elif (
    not st.session_state.whats_new_shown
    and st.session_state.last_seen_version != CURRENT_VERSION
):
    show_whats_new_dialog()
    st.session_state.whats_new_shown = True

st.title(f"💪 {current_user}'s Workout Master Suite")
st.write(
    f"Training tracker for **{current_user}** (BW:"
    f" {st.session_state.body_weight}kg) | Version: **{CURRENT_VERSION}**"
)

with st.expander("🛡️ Privacy & Info", expanded=False):
    st.markdown("""
* **Private:** Your workout logs and profile metrics are isolated to your username.
* **Sync:** Data is synced to the database for multi-device access.
* **Control:** Export your raw data to Excel anytime.
""")

st.markdown("---")

if "selected_page" not in locals() and "selected_page" not in globals():
    selected_page = "📝 Logger Form"

if selected_page == "📝 Logger Form":
    st.subheader("Add Workout or Cardio Activity")

    @st.fragment
    def render_logger_fragment():
        with st.expander(
            "⏱️ Gym-Floor Rest Timer (Live Ticking)", expanded=False
        ):
            t_col1, t_col2, t_col3, t_col4 = st.columns(4)
            with t_col1:
                if st.button("60s Rest", use_container_width=True):
                    st.session_state.rest_timer_seconds = 60
                    st.session_state.rest_timer_total = 60
                    st.rerun()
            with t_col2:
                if st.button("90s Rest", use_container_width=True):
                    st.session_state.rest_timer_seconds = 90
                    st.session_state.rest_timer_total = 90
                    st.rerun()
            with t_col3:
                if st.button("120s Rest", use_container_width=True):
                    st.session_state.rest_timer_seconds = 120
                    st.session_state.rest_timer_total = 120
                    st.rerun()
            with t_col4:
                if st.button("Clear / Stop", use_container_width=True):
                    st.session_state.rest_timer_seconds = 0
                    st.session_state.rest_timer_total = 0
                    st.rerun()

            if st.session_state.rest_timer_seconds > 0:
                total_initial = st.session_state.get(
                    "rest_timer_total", st.session_state.rest_timer_seconds
                )
                mins, secs = divmod(st.session_state.rest_timer_seconds, 60)
                time_format = (
                    f"{mins:02d}:{secs:02d}" if mins > 0 else f"{secs}s"
                )

                st.markdown(
                    f"### ⏳ Rest Countdown: **{time_format}** remaining"
                )
                progress_val = 1.0 - (
                    st.session_state.rest_timer_seconds / max(total_initial, 1)
                )
                st.progress(max(0.0, min(1.0, progress_val)))

                if st.button("🛑 Stop Timer", key="stop_active_timer"):
                    st.session_state.rest_timer_seconds = 0
                    st.session_state.rest_timer_total = 0
                    st.rerun()

                time.sleep(1)
                st.session_state.rest_timer_seconds -= 1
                st.rerun()
            elif st.session_state.rest_timer_seconds == 0 and st.session_state.get(
                "rest_timer_total", 0
            ) > 0:
                st.markdown("### 🔥 **Time's up! Get back to the bar!**")
                st.progress(1.0)
                st.session_state.rest_timer_total = 0
                time.sleep(1.2)
                st.rerun()

        log_type = st.radio(
            "Select Activity Type to Log",
            ["🏋️ Strength & Bodyweight Workout", "🏃 Cardio Session"],
            key="log_type_selector",
            horizontal=True,
        )

        if log_type == "🏋️ Strength & Bodyweight Workout":
            col1, col2 = st.columns(2)
            with col1:
                routine_options = list(ROUTINE_EXERCISES_MAP.keys()) + ["Custom"]
                routine = st.selectbox(
                    "Routine Split / Focus (Pre-saved)",
                    routine_options,
                    key="routine_sel",
                )

                if routine == "Custom":
                    routine_name = st.text_input(
                        "Enter custom routine name",
                        "Custom Focus",
                        key="custom_routine_name",
                    )
                    available_exercises = MASTER_EXERCISE_POOL
                else:
                    routine_name = routine
                    available_exercises = ROUTINE_EXERCISES_MAP.get(routine, [])

            with col2:
                exercise_choice = st.selectbox(
                    "Select Exercise",
                    available_exercises + ["Other (Type Below)"],
                    key="ex_sel",
                )
                if exercise_choice == "Other (Type Below)":
                    exercise_name = st.text_input(
                        "Type Exercise Name", "New Exercise", key="custom_ex_name"
                    )
                else:
                    exercise_name = exercise_choice

            st.markdown("---")
            st.write("🏋️ **Set & Weight Progression**")

            num_blocks = st.selectbox(
                "How many different weight blocks?",
                [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                index=0,
                key="num_blocks_sel",
            )

            with st.form("workout_form"):
                total_sets = 0
                total_volume = 0
                weight_parts = []
                representative_reps = 8

                for i in range(num_blocks):
                    if num_blocks > 1:
                        st.caption(f"Block {i+1}")

                    c1, c2, c3 = st.columns(3)
                    with c1:
                        s = st.number_input(
                            f"Sets ({i+1})",
                            min_value=1,
                            max_value=20,
                            value=2 if i > 0 else 4,
                            key=f"sets_{i}",
                        )
                    with c2:
                        r = st.number_input(
                            f"Reps ({i+1})",
                            min_value=1,
                            max_value=100,
                            value=12 if "Home" in routine else 8,
                            key=f"reps_{i}",
                        )
                    with c3:
                        w = st.number_input(
                            f"Weight kg ({i+1}) (0 for Bodyweight)",
                            min_value=0.0,
                            max_value=500.0,
                            value=0.0 if "Home" in routine else 40.0 + (i * 5.0),
                            step=2.5,
                            key=f"weight_{i}",
                        )

                    total_sets += s
                    if i == 0:
                        representative_reps = r

                    total_volume += s * r * w
                    weight_parts.append(f"{w}kg")

                if len(weight_parts) == 1:
                    weight_str = weight_parts[0]
                elif len(weight_parts) == 2:
                    weight_str = f"{weight_parts[0]} & {weight_parts[1]}"
                else:
                    weight_str = (
                        ", ".join(weight_parts[:-1]) + f" & {weight_parts[-1]}"
                    )

                total_volume_str = f"{total_volume}kg"

                st.info(
                    f"📊 **Summary:** Total Sets: **{total_sets}** | Weight:"
                    f" **{weight_str}** | Total Volume: **{total_volume} kg**"
                )

                st.markdown("---")
                col_rpe, col_date = st.columns(2)
                with col_rpe:
                    rpe = st.slider(
                        "RPE (1-10)",
                        min_value=1.0,
                        max_value=10.0,
                        value=8.0,
                        step=0.5,
                        key="rpe_slider",
                    )
                with col_date:
                    log_date = st.date_input(
                        "Workout Date", datetime.today(), key="lift_date"
                    )

                submitted = st.form_submit_button("Save Workout Entry", type="primary")

                if submitted:
                    try:
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        date_str = log_date.strftime("%Y/%m/%d")
                        cursor.execute(
                            """
                            INSERT INTO workouts (username, date, routine, exercise, sets, reps, weight, total_volume, rpe)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                            (
                                st.session_state.username,
                                date_str,
                                routine_name,
                                exercise_name,
                                total_sets,
                                representative_reps,
                                weight_str,
                                total_volume_str,
                                rpe,
                            ),
                        )
                        conn.commit()

                        new_id = cursor.lastrowid
                        new_row = {
                            "id": new_id,
                            "Date": date_str,
                            "Routine / Focus": routine_name,
                            "Exercise": exercise_name,
                            "Sets": total_sets,
                            "Reps": representative_reps,
                            "Weight (kg)": weight_str,
                            "Total Volume (kg)": total_volume_str,
                            "RPE (1-10)": rpe,
                        }
                        st.session_state.workouts_df = pd.concat(
                            [pd.DataFrame([new_row]), st.session_state.workouts_df],
                            ignore_index=True,
                        )

                        st.success(
                            f"Successfully logged {exercise_name} ({weight_str}) under {routine_name}!"
                        )
                    except Exception as e:
                        st.error(f"Error saving workout entry: {e}")

        else:
            st.write("🏃 **Cardio Metrics**")
            cardio_activity_options = [
                "Outside Running",
                "Indoor Treadmill Run",
                "Keiser Bicycle",
                "Arc Trainer",
                "Assault Bike",
                "Rowing Machine",
                "Other",
            ]
            cardio_act = st.selectbox(
                "Cardio Activity", cardio_activity_options, key="cardio_act_sel"
            )
            if cardio_act == "Other":
                cardio_activity_name = st.text_input(
                    "Type Cardio Activity", "Custom Cardio", key="custom_cardio_name"
                )
            else:
                cardio_activity_name = cardio_act

            with st.form("cardio_form"):
                c1, c2, c3 = st.columns(3)
                with c1:
                    cardio_dist = st.number_input(
                        "Distance (km)",
                        min_value=0.1,
                        max_value=100.0,
                        value=5.0,
                        step=0.1,
                        key="cardio_dist_input",
                    )
                with c2:
                    cardio_time = st.number_input(
                        "Duration (mins)",
                        min_value=1,
                        max_value=600,
                        value=30,
                        step=1,
                        key="cardio_time_input",
                    )
                with c3:
                    cardio_hr = st.number_input(
                        "Avg Heart Rate (bpm)",
                        min_value=0,
                        max_value=220,
                        value=145,
                        step=1,
                        key="cardio_hr_input",
                    )

                if cardio_dist > 0:
                    pace_mins = int(cardio_time // cardio_dist)
                    pace_secs = int(((cardio_time / cardio_dist) - pace_mins) * 60)
                    pace_str = f"{pace_mins}m {pace_secs}s / km"
                else:
                    pace_str = "N/A"

                st.info(
                    f"📊 **Cardio Summary:** Activity: **{cardio_activity_name}** |"
                    f" Distance: **{cardio_dist} km** | Duration: **{cardio_time}"
                    f" mins** | Pace: **{pace_str}**"
                )

                st.markdown("---")
                cardio_date = st.date_input(
                    "Cardio Date", datetime.today(), key="cardio_date_input"
                )

                cardio_submitted = st.form_submit_button(
                    "Save Cardio Entry", type="primary"
                )

                if cardio_submitted:
                    try:
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        date_str = cardio_date.strftime("%Y/%m/%d")
                        cursor.execute(
                            """
                            INSERT INTO cardio (username, date, activity, distance, duration, avg_hr, pace)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                            (
                                st.session_state.username,
                                date_str,
                                cardio_activity_name,
                                float(cardio_dist),
                                int(cardio_time),
                                int(cardio_hr),
                                pace_str,
                            ),
                        )
                        conn.commit()
                        new_c_id = cursor.lastrowid

                        new_c_row = {
                            "id": new_c_id,
                            "Date": date_str,
                            "Activity": cardio_activity_name,
                            "Distance (km)": float(cardio_dist),
                            "Duration (mins)": int(cardio_time),
                            "Avg HR (bpm)": int(cardio_hr),
                            "Pace": pace_str,
                        }
                        st.session_state.cardio_df = pd.concat(
                            [pd.DataFrame([new_c_row]), st.session_state.cardio_df],
                            ignore_index=True,
                        )

                        st.success(f"Successfully logged {cardio_activity_name}!")
                    except Exception as e:
                        st.error(f"Error saving cardio entry: {e}")

    render_logger_fragment()

    st.markdown("---")
    st.subheader(f"📊 My Live Logs ({current_user})")

    @st.fragment
    def render_history_fragment():
        sub_tab_prev1, sub_tab_prev2 = st.tabs(
            ["🏋️ Strength Workouts Log", "🏃 Cardio Sessions Log"]
        )

        with sub_tab_prev1:
            df_log = st.session_state.workouts_df
            if not df_log.empty:
                st.dataframe(
                    df_log.drop(columns=["id"]).head(50), use_container_width=True
                )

                with st.expander("✏️ Edit Workout Entries", expanded=False):
                    workout_edit_options = dict(
                        zip(
                            df_log["id"],
                            df_log["Date"]
                            + " | "
                            + df_log["Routine / Focus"]
                            + " | "
                            + df_log["Exercise"]
                            + " ("
                            + df_log["Weight (kg)"]
                            + ")",
                        )
                    )
                    selected_workout_id = st.selectbox(
                        "Select workout entry to edit",
                        options=list(workout_edit_options.keys()),
                        format_func=lambda x: workout_edit_options[x],
                        key="edit_workout_sel",
                    )

                    if selected_workout_id:
                        w_row = df_log[df_log["id"] == selected_workout_id].iloc[0]
                        with st.form("edit_workout_form"):
                            e_date = st.date_input(
                                "Workout Date",
                                datetime.strptime(w_row["Date"], "%Y/%m/%d").date(),
                                key="edit_w_date",
                            )
                            e_routine = st.text_input(
                                "Routine",
                                w_row["Routine / Focus"],
                                key="edit_w_routine",
                            )
                            e_exercise = st.text_input(
                                "Exercise",
                                w_row["Exercise"],
                                key="edit_w_exercise",
                            )
                            c1, c2, c3 = st.columns(3)
                            with c1:
                                e_sets = st.number_input(
                                    "Sets",
                                    min_value=1,
                                    value=int(w_row["Sets"]),
                                    key="edit_w_sets",
                                )
                            with c2:
                                e_reps = st.number_input(
                                    "Reps",
                                    min_value=1,
                                    value=int(w_row["Reps"]),
                                    key="edit_w_reps",
                                )
                            with c3:
                                e_weight = st.text_input(
                                    "Weight",
                                    value=str(w_row["Weight (kg)"]),
                                    key="edit_w_weight",
                                )

                            c4, c5 = st.columns(2)
                            with c4:
                                e_vol = st.text_input(
                                    "Total Volume",
                                    value=str(w_row["Total Volume (kg)"]),
                                    key="edit_w_vol",
                                )
                            with c5:
                                e_rpe = st.number_input(
                                    "RPE",
                                    min_value=1.0,
                                    max_value=10.0,
                                    value=float(w_row["RPE (1-10)"]),
                                    step=0.5,
                                    key="edit_w_rpe",
                                )

                            submitted_edit = st.form_submit_button("Update Workout")
                            if submitted_edit:
                                conn = get_db_connection()
                                cur = conn.cursor()
                                cur.execute(
                                    """
                                    UPDATE workouts 
                                    SET date = ?, routine = ?, exercise = ?, sets = ?, reps = ?, weight = ?, total_volume = ?, rpe = ?
                                    WHERE id = ?
                                """,
                                    (
                                        e_date.strftime("%Y/%m/%d"),
                                        e_routine,
                                        e_exercise,
                                        e_sets,
                                        e_reps,
                                        e_weight,
                                        e_vol,
                                        e_rpe,
                                        selected_workout_id,
                                    ),
                                )
                                conn.commit()
                                load_user_data_to_state(current_user)
                                st.success("Workout updated successfully!")
                                st.rerun()

                        if st.button(
                            "🗑️ Delete Workout Entry",
                            type="secondary",
                            key="del_workout_btn",
                        ):
                            conn = get_db_connection()
                            cur = conn.cursor()
                            cur.execute(
                                "DELETE FROM workouts WHERE id = ?",
                                (selected_workout_id,),
                            )
                            conn.commit()
                            load_user_data_to_state(current_user)
                            st.success("Workout entry deleted successfully!")
                            st.rerun()
            else:
                st.info("No strength workouts logged yet.")

        with sub_tab_prev2:
            df_cardio_log = st.session_state.cardio_df
            if not df_cardio_log.empty:
                st.dataframe(
                    df_cardio_log.drop(columns=["id"]).head(50),
                    use_container_width=True,
                )

                with st.expander("✏️ Edit Cardio Entries", expanded=False):
                    cardio_edit_options = dict(
                        zip(
                            df_cardio_log["id"],
                            df_cardio_log["Date"]
                            + " | "
                            + df_cardio_log["Activity"]
                            + " ("
                            + df_cardio_log["Distance (km)"].astype(str)
                            + " km)",
                        )
                    )
                    selected_cardio_id = st.selectbox(
                        "Select cardio entry to edit",
                        options=list(cardio_edit_options.keys()),
                        format_func=lambda x: cardio_edit_options[x],
                        key="edit_cardio_sel",
                    )

                    if selected_cardio_id:
                        c_row = df_cardio_log[
                            df_cardio_log["id"] == selected_cardio_id
                        ].iloc[0]
                        with st.form("edit_cardio_form"):
                            ec_date = st.date_input(
                                "Cardio Date",
                                datetime.strptime(
                                    c_row["Date"], "%Y/%m/%d"
                                ).date(),
                                key="edit_c_date",
                            )
                            ec_activity = st.text_input(
                                "Activity",
                                c_row["Activity"],
                                key="edit_c_activity",
                            )
                            cc1, cc2, cc3 = st.columns(3)
                            with cc1:
                                ec_dist = st.number_input(
                                    "Distance (km)",
                                    min_value=0.1,
                                    value=float(c_row["Distance (km)"]),
                                    key="edit_c_dist",
                                )
                            with cc2:
                                ec_dur = st.number_input(
                                    "Duration (mins)",
                                    min_value=1,
                                    value=int(c_row["Duration (mins)"]),
                                    key="edit_c_dur",
                                )
                            with cc3:
                                ec_hr = st.number_input(
                                    "Avg HR (bpm)",
                                    min_value=0,
                                    value=int(c_row["Avg HR (bpm)"]),
                                    key="edit_c_hr",
                                )

                            if ec_dist > 0:
                                ep_mins = int(ec_dur // ec_dist)
                                ep_secs = int(
                                    ((ec_dur / ec_dist) - ep_mins) * 60
                                )
                                ec_pace = f"{ep_mins}m {ep_secs}s / km"
                            else:
                                ec_pace = "N/A"

                            submitted_c_edit = st.form_submit_button(
                                "Update Cardio Entry"
                            )
                            if submitted_c_edit:
                                conn = get_db_connection()
                                cur = conn.cursor()
                                cur.execute(
                                    """
                                    UPDATE cardio 
                                    SET date = ?, activity = ?, distance = ?, duration = ?, avg_hr = ?, pace = ?
                                    WHERE id = ?
                                """,
                                    (
                                        ec_date.strftime("%Y/%m/%d"),
                                        ec_activity,
                                        ec_dist,
                                        ec_dur,
                                        ec_hr,
                                        ec_pace,
                                        selected_cardio_id,
                                    ),
                                )
                                conn.commit()
                                load_user_data_to_state(current_user)
                                st.success("Cardio entry updated successfully!")
                                st.rerun()

                        if st.button(
                            "🗑️ Delete Cardio Entry",
                            type="secondary",
                            key="del_cardio_btn",
                        ):
                            conn = get_db_connection()
                            cur = conn.cursor()
                            cur.execute(
                                "DELETE FROM cardio WHERE id = ?",
                                (selected_cardio_id,),
                            )
                            conn.commit()
                            load_user_data_to_state(current_user)
                            st.success("Cardio entry deleted successfully!")
                            st.rerun()
            else:
                st.info("No cardio sessions logged yet.")

    render_history_fragment()

elif selected_page == "🎯 Goals & Workout Plan":
    st.subheader("🎯 Goals & Training Objectives")
    st.markdown(f"""
- **Primary Goal:** {st.session_state.goal}
- **Target Body Weight:** {st.session_state.target_bw} kg
- **Target Body Fat:** {st.session_state.target_bf}%
""")
    st.markdown("---")
    st.subheader("🏋️ Routine Split Pre-sets")
    st.write(
        "Use the Logger Form tab to instantly select pre-saved routines like"
        " **Warm-ups & Mobility** or **Home Workouts (No Equipment)** to"
        " auto-fill exercise selections."
    )

elif selected_page == "⚖️ Body Weight Tracker":
    st.subheader("⚖️ Body Weight Tracker")

    @st.fragment
    def render_bw_fragment():
        with st.form("bw_form"):
            bw_date = st.date_input("Date", datetime.today())
            new_bw = st.number_input(
                "Body Weight (kg)",
                min_value=30.0,
                max_value=250.0,
                value=float(st.session_state.body_weight),
                step=0.1,
            )
            bw_notes = st.text_input("Notes (Optional)", "")
            bw_submitted = st.form_submit_button("Log Body Weight", type="primary")

            if bw_submitted:
                conn = get_db_connection()
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO body_weight (username, date, body_weight, notes) VALUES (?, ?, ?, ?)",
                    (current_user, bw_date.strftime("%Y/%m/%d"), new_bw, bw_notes),
                )
                conn.commit()
                load_user_data_to_state(current_user)
                st.success("Body weight logged successfully!")

        df_bw = st.session_state.bw_df
        if not df_bw.empty:
            st.markdown("---")
            st.subheader("📈 Weight Trend")
            st.dataframe(df_bw.drop(columns=["id"]), use_container_width=True)
            st.line_chart(df_bw.set_index("Date")["Body Weight (kg)"])

    render_bw_fragment()

elif selected_page == "📈 Progress & Analytics":
    st.subheader("📈 Phase 1: Advanced Analytics & Predictive Engine")

    @st.fragment
    def render_analytics_fragment():
        df_workouts = st.session_state.workouts_df

        if not df_workouts.empty:
            st.markdown("### 🧠 Estimated 1RM (Epley Formula)")
            st.caption(
                "Calculated using standard formula: 1RM = Weight x (1 + Reps / 30)"
            )

            core_lifts = [
                "Barbell Bench Press",
                "Barbell Back Squat",
                "Romanian Deadlift",
                "Overhead Barbell Press",
            ]
            df_core = df_workouts[df_workouts["Exercise"].isin(core_lifts)].copy()

            if not df_core.empty:
                def parse_max_weight(w_str):
                    try:
                        parts = str(w_str).replace("kg", "").split("&")
                        return max([float(p.strip()) for p in parts if p.strip()])
                    except Exception:
                        return 0.0

                df_core["NumericWeight"] = df_core["Weight (kg)"].apply(
                    parse_max_weight
                )
                df_core["Estimated1RM"] = df_core["NumericWeight"] * (
                    1 + df_core["Reps"] / 30.0
                )

                summary_1rm = (
                    df_core.groupby("Exercise")["Estimated1RM"]
                    .max()
                    .reset_index()
                )
                summary_1rm.columns = ["Core Exercise", "Est. Max 1RM (kg)"]
                st.dataframe(summary_1rm, use_container_width=True)
            else:
                st.info(
                    "Log core lifts (Bench Press, Squat, Deadlift) to view"
                    " calculated 1RM metrics."
                )

            st.markdown("---")
            st.markdown("### 📈 Linear Trend Forecasting")
            df_bw_trend = st.session_state.bw_df
            if len(df_bw_trend) >= 2:
                df_bw_trend["DateParsed"] = pd.to_datetime(
                    df_bw_trend["Date"], format="%Y/%m/%d"
                )
                df_bw_trend = df_bw_trend.sort_values("DateParsed")
                latest_bw = df_bw_trend["Body Weight (kg)"].iloc[-1]
                target_bw = st.session_state.target_bw

                st.write(
                    f"Current Body Weight: **{latest_bw} kg** | Target Milestone:"
                    f" **{target_bw} kg**"
                )

                x = (
                    df_bw_trend["DateParsed"] - df_bw_trend["DateParsed"].min()
                ).dt.days.values
                y = df_bw_trend["Body Weight (kg)"].values
                if x[-1] > x[0]:
                    slope = (y[-1] - y[0]) / (x[-1] - x[0])
                    if slope != 0:
                        days_needed = (target_bw - latest_bw) / slope
                        if days_needed > 0:
                            projected_date = datetime.today() + timedelta(
                                days=int(days_needed)
                            )
                            formatted_date_str = projected_date.strftime(
                                "%B %d, %Y"
                            )
                            st.success(
                                f"🎯 At your current linear trend rate, you are"
                                f" projected to hit your milestone of **{target_bw}"
                                f" kg** around **{formatted_date_str}**."
                            )
                        else:
                            st.info(
                                "Your current trend is moving in the direction of"
                                " your target milestone!"
                            )
                    else:
                        st.info(
                            "Body weight trend is currently stable (zero slope)."
                        )
                else:
                    st.info(
                        "Body weight trend forecasting requires entries across"
                        " multiple days."
                    )
            else:
                st.info(
                    "Log at least 2 body weight entries to activate linear trend"
                    " forecasting."
                )

            st.markdown("---")
            st.markdown("### 📊 Complete Training Volume History")
            st.dataframe(df_workouts.head(15), use_container_width=True)
        else:
            st.info("Log some workouts to view your advanced analytics data.")

    render_analytics_fragment()

elif selected_page == "📖 Glossary & Feedback":
    st.subheader("📖 Exercise Reference & Feedback")

    with st.expander("🔥 Warm-ups & Mobility Guide", expanded=False):
        st.markdown("""
- **Dynamic Arm Circles:** Rotate arms forward and backward in controlled circles to warm up rotator cuffs and shoulder joints.
- **Leg Swings:** Swing legs forward/backward and side-to-side to loosen up hip flexors and hamstrings.
- **Cat-Cow Stretch:** Alternate between arching and rounding your back on hands and knees to mobilize the spine.
- **World's Greatest Stretch:** A deep multi-planar lunge and twist movement targeting hips, thoracic spine, and groin.
- **Band Pull-Aparts:** Pull a resistance band apart across your chest to activate rear delts and upper back.
- **Inchworms:** Walk hands out from a standing position into a high plank and back to stretch hamstrings and shoulders.
- **Bodyweight Squats:** Perform smooth, controlled bodyweight squats to lubricate knee and hip joints before lifting.
        """)

    with st.expander("🏠 Home Exercises Reference Guide (No Equipment)", expanded=False):
        st.markdown("""
- **Plank:** Hold your body in a straight line on your elbows and toes to strengthen your deep core.
- **Crunches:** Lift your shoulders off the floor while lying on your back to target your upper abs.
- **Bicycle Crunches:** Bring your opposite elbow to your opposite knee in a pedaling motion to work your obliques (side abs).
- **Russian Twists:** Sit, lean back slightly, and twist your torso side to side (you can hold a weight or water bottle).
- **Leg Raises:** Lift your straight legs up while lying on your back to target your lower abs.
- **Mountain Climbers:** Start in a push-up position and drive your knees toward your chest quickly to add cardio.
        """)

    with st.expander("🏋️ Gym Exercises Reference Guide (With Equipment)", expanded=False):
        st.markdown("""
- **Hanging Leg Raises:** Hang from a pull-up bar and raise your legs or knees upward.
- **Cable Woodchoppers:** Use a cable machine to pull weight diagonally across your body for rotational strength.
- **Ab Wheel Rollout:** Kneel on the floor and roll an ab wheel forward and back, which is very intense for the entire core.
- **Weighted Decline Crunches:** Lie on a decline bench while holding a weight plate against your chest to make crunches harder.
- **Pallof Press:** Stand sideways next to a cable machine and press the handle straight out to resist rotation.
        """)

    st.markdown("---")
    with st.form("feedback_form"):
        tester_name = st.text_input("Your Name", current_user)
        rating = st.slider("Rating (1-5)", 1, 5, 5)
        category = st.selectbox(
            "Category",
            ["Bug Report", "Feature Request", "General Feedback"],
        )
        message = st.text_area("Feedback Message")
        fb_submitted = st.form_submit_button("Submit Feedback")

        if fb_submitted:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO reviews (date, time, tester_name, rating, category, message) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    datetime.today().strftime("%Y/%m/%d"),
                    datetime.now().strftime("%H:%M"),
                    tester_name,
                    rating,
                    category,
                    message,
                ),
            )
            conn.commit()
            st.success("Thank you for your feedback!")

elif selected_page == "🔒 Admin Dashboard":
    st.subheader("🔒 Admin Dashboard")
    st.markdown("### 👥 Registered User Profiles")
    try:
        conn = get_db_connection()
        df_profiles = pd.read_sql_query(
            "SELECT username, body_weight, gender, age, height, goal, target_bw, target_bf, last_seen_version, has_seen_onboarding FROM profiles",
            conn,
        )
        st.dataframe(df_profiles, use_container_width=True)
    except Exception as e:
        st.error(f"Could not load profiles: {e}")

    st.markdown("---")
    if st.button("⚠️ Reset Database (Danger)", type="secondary"):
        st.warning("Database reset trigger disabled for production safety.")

elif selected_page == "📢 What's New Log":
    st.subheader("📢 What's New Log")
    for ver, bullets in CHANGELOG.items():
        st.markdown(f"### Version {ver}")
        for bullet in bullets:
            st.markdown(f"- {bullet}")
        st.markdown("---")
