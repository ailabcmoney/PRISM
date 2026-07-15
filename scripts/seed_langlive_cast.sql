-- 一次性資料 seed：把兩場 langlive 直播的佔位主播換成真實卡司 + 多主播關聯。
--
-- 來源：CastScout 從留言/送禮 log 推斷卡司，主播 id 用留言 promo 裡的浪 live 平台 ID。
-- 已於 2026-07-16 套用到正式機（Lightsail prism-db）。冪等，可重跑。
-- 套用方式：psql "$PRISM_DATABASE_URL" -f scripts/seed_langlive_cast.sql
BEGIN;

-- 0) 一場多主播的關聯表（若還沒有；與 backend/store/db.py 同定義）
CREATE TABLE IF NOT EXISTS session_streamers (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    streamer_id TEXT NOT NULL REFERENCES streamers(id),
    role TEXT NOT NULL DEFAULT 'host',
    PRIMARY KEY (session_id, streamer_id)
);
CREATE INDEX IF NOT EXISTS idx_session_streamers_streamer ON session_streamers(streamer_id);

-- 1) 建立真實主播（ON CONFLICT 更新名字，可重跑）
INSERT INTO streamers (id, name, created_at) VALUES
    ('1200115', '黃韋綸', now()::text),
    ('7000057', '緯謙',   now()::text),
    ('6166275', '伊品',   now()::text),
    ('3650589', '易沄',   now()::text),
    ('6166027', '棗泥',   now()::text),
    ('6709696', '嘉儀',   now()::text),
    ('6708969', '羽翎',   now()::text)
ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name;

-- 2) session 主要主持改指向真實主播 + 換像樣的標題
UPDATE sessions SET streamer_id = '1200115', title = '黃韋綸 × 緯謙 男神秀'
    WHERE id = 'bb7113f2e62d4704addfc4252b57a2cd';
UPDATE sessions SET streamer_id = '6166275', title = '伊品・易沄・棗泥・嘉儀・羽翎'
    WHERE id = '7a7ee99e33e44ce99e6967bf96fe2103';

-- 3) 完整卡司關聯（多對多；同對重跑更新 role）
INSERT INTO session_streamers (session_id, streamer_id, role) VALUES
    ('bb7113f2e62d4704addfc4252b57a2cd', '1200115', 'host'),
    ('bb7113f2e62d4704addfc4252b57a2cd', '7000057', 'guest'),
    ('7a7ee99e33e44ce99e6967bf96fe2103', '6166275', 'host'),
    ('7a7ee99e33e44ce99e6967bf96fe2103', '3650589', 'host'),
    ('7a7ee99e33e44ce99e6967bf96fe2103', '6166027', 'host'),
    ('7a7ee99e33e44ce99e6967bf96fe2103', '6709696', 'host'),
    ('7a7ee99e33e44ce99e6967bf96fe2103', '6708969', 'host')
ON CONFLICT (session_id, streamer_id) DO UPDATE SET role = EXCLUDED.role;

-- 4) 清掉孤兒佔位主播（已無 session 指向）
DELETE FROM streamers WHERE id IN ('3654414', '6910008');

COMMIT;
