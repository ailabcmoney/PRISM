from backend.asr.whisper import Word, split_by_punctuation


def _w(text: str, start: float, end: float) -> Word:
    return Word(word=text, start=start, end=end)


def test_sentence_ending_punctuation_breaks_immediately():
    words = [_w("你好", 0.0, 0.5), _w("。", 0.5, 0.6), _w("今天", 0.7, 1.2)]
    lines = split_by_punctuation(words)
    assert len(lines) == 2
    assert lines[0].text == "你好"  # 句末標點被修掉


def test_question_mark_is_kept():
    """！？… 保留（語氣），。，、；：修掉。"""
    words = [_w("真的嗎", 0.0, 0.8), _w("？", 0.8, 0.9), _w("好", 1.0, 1.3)]
    lines = split_by_punctuation(words)
    assert lines[0].text == "真的嗎？"


def test_comma_needs_ten_chars_to_break():
    """逗頓標點要累積滿 10 字才斷，不然字幕會碎成一堆短行。"""
    short = [_w("好", 0.0, 0.2), _w("，", 0.2, 0.3), _w("然後呢", 0.4, 1.0)]
    assert len(split_by_punctuation(short)) == 1  # 「好，」才 2 字，不斷

    nine = [_w("今天天氣真的很好", 0.0, 1.5), _w("，", 1.5, 1.6), _w("我們出去玩", 1.7, 2.5)]
    assert len(split_by_punctuation(nine)) == 1  # 8 字 + 逗號 = 9，還差 1 字

    ten = [_w("今天天氣真的很好耶", 0.0, 1.5), _w("，", 1.5, 1.6), _w("我們出去玩", 1.7, 2.5)]
    assert len(split_by_punctuation(ten)) == 2  # 9 字 + 逗號 = 10，斷


def test_long_run_without_punctuation_is_force_broken():
    """22 字兜底：whisper 常常整段不給標點。"""
    words = [_w("字", i * 0.2, i * 0.2 + 0.15) for i in range(30)]
    lines = split_by_punctuation(words)
    assert len(lines) >= 2
    assert all(len(line.text) <= 22 for line in lines)


def test_punctuation_inside_a_word_does_not_break():
    """只看詞的最後一個字。標點出現在詞中間不是句界。"""
    words = [_w("等等，我", 0.0, 1.0), _w("先講完這個很長的句子", 1.0, 2.0)]
    assert len(split_by_punctuation(words)) == 1


def test_long_pause_breaks_the_line():
    """詞間隔 > 0.6s 視為換句。"""
    words = [_w("你好", 0.0, 0.5), _w("嗨", 2.0, 2.3)]  # 間隔 1.5s
    assert len(split_by_punctuation(words)) == 2


def test_decimal_point_does_not_break():
    """半形句點不收（避免 3.14 被切成兩句）。"""
    words = [_w("圓周率是3", 0.0, 1.0), _w(".", 1.0, 1.1), _w("14", 1.1, 1.5)]
    assert len(split_by_punctuation(words)) == 1


def test_empty_input():
    assert split_by_punctuation([]) == []


def test_defaults_are_medium_and_beam5():
    from backend.asr.whisper import FasterWhisperASR

    asr = FasterWhisperASR()
    assert asr.model_size == "medium"
    assert asr.beam_size == 5
