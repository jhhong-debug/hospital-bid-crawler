-- Supabase SQL Editor에서 실행하세요

-- 1. articles 테이블 (수집 결과 + 중복 제거)
CREATE TABLE IF NOT EXISTS articles (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    hospital_name TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    posted_date TEXT,
    deadline TEXT,
    matched_keyword TEXT,
    collected_at TIMESTAMPTZ DEFAULT now(),
    dedup_key TEXT UNIQUE NOT NULL
);

CREATE INDEX idx_articles_collected_at ON articles (collected_at DESC);
CREATE INDEX idx_articles_hospital ON articles (hospital_name);

-- 2. crawl_logs 테이블 (실행 이력)
CREATE TABLE IF NOT EXISTS crawl_logs (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    ran_at TIMESTAMPTZ DEFAULT now(),
    trigger TEXT DEFAULT 'manual',
    success_count INT DEFAULT 0,
    fail_count INT DEFAULT 0,
    total_scraped INT DEFAULT 0,
    new_count INT DEFAULT 0,
    elapsed_sec NUMERIC(5,1),
    error_detail TEXT
);

CREATE INDEX idx_crawl_logs_ran_at ON crawl_logs (ran_at DESC);

-- 3. RLS (Row Level Security) - 공개 읽기, 서비스 키로만 쓰기
ALTER TABLE articles ENABLE ROW LEVEL SECURITY;
ALTER TABLE crawl_logs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow public read on articles" ON articles FOR SELECT USING (true);
CREATE POLICY "Allow service insert on articles" ON articles FOR INSERT WITH CHECK (true);

CREATE POLICY "Allow public read on crawl_logs" ON crawl_logs FOR SELECT USING (true);
CREATE POLICY "Allow service insert on crawl_logs" ON crawl_logs FOR INSERT WITH CHECK (true);
