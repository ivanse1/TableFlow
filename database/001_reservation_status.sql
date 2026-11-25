ALTER TABLE reservations
ADD COLUMN IF NOT EXISTS status VARCHAR(16) NOT NULL DEFAULT 'scheduled'
    CHECK (status IN ('scheduled', 'arrived', 'departed', 'cancelled'));
