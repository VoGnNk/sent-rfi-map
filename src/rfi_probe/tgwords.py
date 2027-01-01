"""Ключові слова для постів Telegram: місця, теми, правило відбору (укр., рос., англ.; корені, регістр не важливий)."""
from __future__ import annotations
import re

PLACES = {
    "kerch_bridge": r"\bкерч\w*|\bkerch\w*|крим\w+ м[іо]ст\w*|крым\w+ мост\w*|crimea\w* bridge|\bтаман[ьиіс]\w*|\btaman\b|порт\w* кавказ|\bтузл\w*|\bтемрюк\w*|\bчушк[аиеу]\b",
    "sevastopol": r"севастопол\w*|sevastopol|\bхерсонес\b|\bинкерман\w*|\bінкерман\w*",
    "belbek": r"бельбек\w*|belbek|\bкач[аеиі]\b|гвардейск\w+ аэродром\w*|гвардійськ\w+ аеродром\w*",
    "saky": r"\bсак[иіа]\b|\bсаках\b|\bсакськ\w+|\bсакск\w+|новофедор[оі]вк\w*|\bsaky\b|\bsaki\b|[єе]впатор\w+",
    "dzhankoi": r"джанко\w+|dzhanko[iy]|\bчонгар\w*|\bармянск\b|\bармянськ\b",
    "feodosia": r"феодос\w+|feodos\w+|\bкировск\w+ аэродром|\bкіровськ\w+ аеродром|\bсудак\w*",
    "crimea": r"\bкрим\w*|\bкрым\w*|\bcrimea\w*|с[иі]мфероп\w+|\bтарханкут\w*",
    "melitopol": r"мел[иі]топол\w*|melitopol", "berdiansk": r"бердянс\w+|berd[iy]ansk", "mariupol": r"мар[иі]упол\w*|mariupol",
    "donetsk": r"\bдонец[кь]\w*|\bdonetsk|макеевк\w*|макіївк\w*", "luhansk": r"луган\w+|\blu[hg]ansk|алчевс\w+",
    "rostov": r"ростов\w*|\brostov\w*|таганрог\w*|батайск\w*|новочеркас\w+|новошахт\w+",
    "primorsko_akhtarsk": r"приморск\w*[- ]ахтарск\w*|приморсько[- ]ахтарськ\w*|akhtarsk|\bейск\w*|\bєйськ\w*",
    "morozovsk": r"морозовс[кь]\w*|morozovsk|миллеров\w+|міллеров\w+",
    "novorossiysk": r"новоросс[иі]\w+|новорос[іи]йс\w+|novoross\w+|\bанап\w+|геленджик\w*|шесхар[иі]с\w*",
    "tuapse": r"туапс\w+|tuapse", "krasnodar": r"краснодар\w*|krasnodar|\bкубан\w+|славянск\w*[- ]на[- ]кубани|\bсочи\b|\bсочі\b|\bадлер\w*",
    "volgograd": r"волгоград\w*|volgograd|ахтубинс\w+|ахтубінс\w+", "engels": r"энгельс\w*|енгельс\w*|\bengels\b|саратов\w*",
    "belgorod": r"белгород\w*|бєлгород\w*|belgorod", "kursk": r"\bкурс(?:к|ьк)\w*|\bkursk\b", "moscow": r"\bмоскв\w+|подмосков\w+|підмосков\w+|\bmoscow\b",
    "black_sea": r"ч[её]рн\w+ мор\w+|чорн\w+ мор\w+|black sea|азовс\w+ мор\w+|sea of azov|чф рф|черноморск\w+ флот|чорноморськ\w+ флот",
}
TOPICS = {
    "strike": r"вибух\w*|взрыв\w*|explosion\w*|прил[іье]?[оіёе]т\w*|\bудар(?!ени|ник|ниц)\w*|\bstrike[sd]?\b|\bstruck\b|\bатак\w+|\battack\w*|обстр[іе]л\w*|ура(?:ж|з)\w+|пора(?:жен|зил)\w*|влучан\w+|попадан\w+",
    "drone": r"\bбпла\b|\bбпак\b|\bбеспилотн\w+|безп[іи]лотн\w+|\bдрон\w*|\bdrones?\b|\buavs?\b|безэкипаж\w+|безек[іи]паж\w+|\bбек\w{0,2}\b|\bfp-?[1259]\b|\bлют(?:ий|ого|і|ый|ые)\b|\bmagura\b|\bмагур\w+|sea baby",
    "missile": r"\bракет\w*|\bmissiles?\b|storm shadow|\bscalp\b|\batacms\b|нептун\w*|\bneptune\b|фламинго|фламінго|\bflamingo\b",
    "airdefence": r"\bппо\b|\bпво\b|air defen[cs]e|\bзрк\b|\bзрпк\b|\bс-?[34]00\w*|\bs-?[34]00\b|панцир\w*|\bpantsir\b|\bбук-?м\w*|\bтор-?м[12]\w*|збит(?!к)\w+|сбит\w+|перехоплен\w+|перехва[тч]\w+|в[іи]дбит\w+|отраж\w+",
    "radar": r"\bрлс\b|\bрлк\b|\bрадар\w*|\bradars?\b|радиолокац\w+|рад[іи]олокац\w+|небо-[мсу]\b|подл[её]т\w*-?к?1|\bкаста-?2\w*|противник-?г\w*|противник-ге|\bгамма-?[дс]\w*|\bп-18\b|\bмыс-?м?1\w*|\b48я6\w*|\b91н6\w*|\b92н6\w*|\b96л6\w*",
    "ew": r"\bр[эе]б(?:ом|у|а)?\b|глуш[іие]\w+|заглуш\w+|подавлен\w+ (?:связ|сигнал|gps)\w*|придушен\w+ (?:зв|сигнал|gps)\w*|\bjamm(?:ing|ers?|ed)\b|electronic warfare|спуф[иі]нг\w*|\bspoofing\b|\bgps\b|\bгнсс\b|красух\w+|мурманск-?бн|поле-?21|радиопомех\w*|рад[іи]оперешкод\w*",
    "alert": r"повітр\w+ тривог\w*|воздушн\w+ тревог\w*|тревог\w+ по б\w+|ракетн\w+ опасност\w*|беспилотн\w+ опасност\w*|\bков[её]р\b|аэропорт\w* .{0,40}(?:ограничен|закрыт)\w*|мост\w* .{0,30}(?:перекры|закрыт)\w*|м[іо]ст\w* .{0,30}(?:перекри|закрит)\w*",
    "campaign": r"middle ?-?strikes?|m[іи]ддл ?-?стра[йи]к\w*|м[иі]д[- ]?стра[йи]к\w*|deep ?-?strikes?|д[иі]п ?-?стра[йи]к\w*|mid-?range|medium-range|long-range|дал[ье]к\w+ удар\w*|дальнобойн\w+|далекобійн(?!ик)\w+|оперативн\w+ глибин\w*|оперативн\w+ глубин\w*",
    "ops": r"\bгур\b|\bсбу\b|\bссо\b|\bсбс\b|\balpha\b|центр\w* .?альфа\w*|павутин\w+|паутин\w+|spiderweb|примар[иі]\w*|prymary|\bмадяр\w*|птах\w+ мадяра|unmanned systems forces|сил\w* безп[іи]лотн\w+ систем|генштаб\w*|general staff|морськ\w+ п[іе]хот\w*",
    "ships": r"фрегат\w*|\bfrigate\w*|корвет\w*|\bcorvette\w*|корабел\w*|корабл\w+|\bwarships?\b|п[іо]дводн\w+ (?:човн|лодк)\w*|\bsubmarine\w*",
}
P_RE = {k: re.compile(v, re.I) for k, v in PLACES.items()}
T_RE = {k: re.compile(v, re.I) for k, v in TOPICS.items()}


def classify(text: str) -> tuple[list[str], list[str]]:
    """Місця й теми, які згадано в тексті."""
    return [k for k, r in P_RE.items() if r.search(text)], [k for k, r in T_RE.items() if r.search(text)]


def keep(places: list[str], topics: list[str]) -> bool:
    """Беремо пост, якщо це активність у нашому районі або мова про радари, РЕБ чи кампанію ударів будь-де."""
    t = set(topics)
    return bool((places and t - {"ops", "ships"}) or t & {"radar", "ew", "campaign"} or ("ops" in t and t & {"strike", "drone", "missile"}))
