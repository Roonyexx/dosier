import html
import json
import re
from datetime import date
from typing import Dict, List, Optional
from urllib.parse import quote_plus, unquote, urlparse

import requests

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from core.models import Person, SearchResultItem
from modules.base import BaseSearchModule


class VKModule(BaseSearchModule):
    MAX_SEARCH_RESULTS = 25
    MAX_PROFILE_CHECKS = 8
    MAX_FINDINGS = 5

    PROFILE_SLUG_RE = re.compile(r"^(id\d+|[A-Za-z0-9_.]{3,})$")
    CONTENT_PREFIX_RE = re.compile(
        r"^(wall|video|photo|album|topic|public|club|event|market|story|clip|app|audios?|docs?|im|feed|search|friends|groups|write|mail|login|dev)[-_0-9]"
    )
    NAME_TOKEN_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")
    VK_ID_RE = re.compile(r"(?<!\d)id(\d{5,12})(?!\d)", re.IGNORECASE)
    VK_ID_LABEL_RE = re.compile(r"\bID\s*[:#]?\s*(\d{5,12})\b", re.IGNORECASE)

    RESERVED_SLUGS = {
        "about",
        "ads",
        "away.php",
        "feed",
        "friends",
        "groups",
        "im",
        "login",
        "search",
        "settings",
        "support",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
            }
        )

    def search(self, name: str, city: Optional[str] = None) -> Person:
        person = Person(name=name)

        profile_urls = self._collect_profile_urls(name, city)
        parsed_profiles: List[Dict[str, object]] = []

        for profile_url in profile_urls[: self.MAX_PROFILE_CHECKS]:
            user_data = self._fetch_profile_user_data(profile_url)
            if not user_data:
                person.links.append(profile_url)
                continue

            profile = self._normalize_profile_data(profile_url, user_data)
            if not profile:
                person.links.append(profile_url)
                continue
            parsed_profiles.append(profile)

        if not parsed_profiles:
            person.findings.append(
                SearchResultItem(
                    source="VK",
                    url=self._build_vk_search_url(name),
                    title=f"Поиск ВКонтакте: {name}",
                    snippet="Публичные профили не найдены или недоступны без авторизации.",
                )
            )
            return person

        ranked_profiles = sorted(
            parsed_profiles,
            key=lambda p: self._profile_score(p, name, city),
            reverse=True,
        )

        best_profile = ranked_profiles[0]
        self._apply_profile_to_person(person, best_profile)

        for profile in ranked_profiles[: self.MAX_FINDINGS]:
            profile_url = str(profile.get("url", ""))
            if profile_url:
                person.links.append(profile_url)
            person.workplaces.extend(profile.get("workplaces", []))

            person.findings.append(
                SearchResultItem(
                    source="VK",
                    url=profile_url,
                    title=f"Профиль VK: {profile.get('full_name', 'Неизвестно')}",
                    snippet=self._build_profile_snippet(profile),
                )
            )

        person.links = list(dict.fromkeys(person.links))
        person.workplaces = list(dict.fromkeys(person.workplaces))
        return person

    def _collect_profile_urls(self, name: str, city: Optional[str]) -> List[str]:
        quoted_name = f'"{name}"'
        queries = [
            f"site:vk.com {quoted_name} inurl:id",
            f"site:vk.com/id {quoted_name}",
            f"site:vk.com {quoted_name}",
        ]
        if city:
            queries.insert(1, f'site:vk.com {quoted_name} "{city}" inurl:id')
            queries.insert(2, f'site:vk.com {quoted_name} "{city}"')

        best_scores: Dict[str, int] = {}
        url_order: Dict[str, int] = {}
        seq = 0
        for query in queries:
            try:
                with DDGS() as ddgs:
                    results = list(ddgs.text(query, max_results=self.MAX_SEARCH_RESULTS))
            except Exception:
                continue

            for result in results:
                normalized_url = self._normalize_vk_profile_url(result.get("href", ""))
                if normalized_url:
                    pass
                else:
                    normalized_url = self._extract_vk_id_url_from_result(result)

                if not normalized_url:
                    continue

                score = self._score_search_result(result, name, city, normalized_url)
                if normalized_url not in best_scores or score > best_scores[normalized_url]:
                    best_scores[normalized_url] = score
                if normalized_url not in url_order:
                    url_order[normalized_url] = seq
                    seq += 1

        ranked = sorted(
            best_scores.items(),
            key=lambda item: (item[1], -url_order[item[0]]),
            reverse=True,
        )
        return [url for url, _ in ranked]

    def _score_search_result(
        self, result: Dict[str, object], name: str, city: Optional[str], url: str
    ) -> int:
        score = 0
        joined_text = " ".join(
            [
                self._clean_text(result.get("title")).lower(),
                self._clean_text(result.get("body")).lower(),
            ]
        )

        for token in self.NAME_TOKEN_RE.findall(name.lower()):
            if len(token) > 1 and token in joined_text:
                score += 2

        if city and city.lower() in joined_text:
            score += 4

        slug = url.rsplit("/", 1)[-1].lower()
        if not slug.startswith("id"):
            score += 2

        href = self._clean_text(result.get("href")).lower()
        if "vk.com/" in href:
            score += 1

        return score

    def _extract_vk_id_url_from_result(self, result: Dict[str, object]) -> Optional[str]:
        href = self._clean_text(result.get("href"))
        url_based_id = self._extract_id_from_url_like_href(href)
        if url_based_id:
            return f"https://vk.com/id{url_based_id}"

        text_parts = [
            href,
            self._clean_text(result.get("title")),
            self._clean_text(result.get("body")),
        ]
        merged_text = " ".join(part for part in text_parts if part)

        label_match = self.VK_ID_LABEL_RE.search(merged_text)
        if label_match:
            return f"https://vk.com/id{label_match.group(1)}"

        match = self.VK_ID_RE.search(merged_text)
        if not match:
            return None
        return f"https://vk.com/id{match.group(1)}"

    @staticmethod
    def _extract_id_from_url_like_href(href: str) -> Optional[str]:
        if not href:
            return None

        raw_href = href
        if raw_href.startswith("//"):
            raw_href = f"https:{raw_href}"
        elif not raw_href.startswith(("http://", "https://")):
            raw_href = f"https://{raw_href.lstrip('/')}"

        parsed = urlparse(raw_href)
        host = parsed.netloc.lower()
        if "vk" not in host:
            return None

        for segment in parsed.path.split("/"):
            segment = segment.strip()
            if segment.isdigit() and 5 <= len(segment) <= 12:
                return segment
        return None

    def _normalize_vk_profile_url(self, url: str) -> Optional[str]:
        if not url:
            return None

        raw_url = url.strip()
        if raw_url.startswith("//"):
            raw_url = f"https:{raw_url}"
        elif not raw_url.startswith(("http://", "https://")):
            raw_url = f"https://{raw_url.lstrip('/')}"

        parsed = urlparse(raw_url)
        hostname = parsed.netloc.lower()
        if hostname.startswith("www."):
            hostname = hostname[4:]
        if hostname not in {"vk.com", "m.vk.com"}:
            return None

        path = unquote(parsed.path or "").strip("/")
        if not path:
            return None

        slug = path.split("/")[0].strip()
        slug_lower = slug.lower()

        if slug_lower in self.RESERVED_SLUGS:
            return None
        if slug_lower.endswith(".php"):
            return None
        if self.CONTENT_PREFIX_RE.match(slug_lower):
            return None
        if not self.PROFILE_SLUG_RE.fullmatch(slug):
            return None

        return f"https://vk.com/{slug}"

    def _fetch_profile_user_data(self, profile_url: str) -> Optional[Dict[str, object]]:
        try:
            response = self.session.get(profile_url, timeout=20)
        except requests.RequestException:
            return None

        if response.status_code != 200:
            return None

        return self._extract_users_get_payload(response.text)

    def _extract_users_get_payload(self, html_source: str) -> Optional[Dict[str, object]]:
        marker = "window.cur = Object.assign(window.cur || {}, "
        decoder = json.JSONDecoder()
        start_pos = 0

        while True:
            marker_pos = html_source.find(marker, start_pos)
            if marker_pos == -1:
                return None

            json_start = marker_pos + len(marker)
            try:
                payload, _ = decoder.raw_decode(html_source[json_start:])
            except json.JSONDecodeError:
                start_pos = marker_pos + 1
                continue

            prefetch = payload.get("apiPrefetchCache")
            if isinstance(prefetch, list):
                for entry in prefetch:
                    if not isinstance(entry, dict):
                        continue
                    if entry.get("method") != "users.get":
                        continue
                    response = entry.get("response")
                    if isinstance(response, list) and response and isinstance(response[0], dict):
                        return response[0]

            start_pos = marker_pos + 1

    def _normalize_profile_data(
        self, source_url: str, user_data: Dict[str, object]
    ) -> Optional[Dict[str, object]]:
        user_id = user_data.get("id")
        screen_name = self._clean_text(
            user_data.get("screen_name") or user_data.get("domain")
        )
        first_name = self._clean_text(user_data.get("first_name"))
        last_name = self._clean_text(user_data.get("last_name"))
        full_name = " ".join(part for part in [first_name, last_name] if part).strip()

        if not full_name and not screen_name and not user_id:
            return None

        if screen_name and self.PROFILE_SLUG_RE.fullmatch(screen_name):
            profile_url = f"https://vk.com/{screen_name}"
        elif isinstance(user_id, int):
            profile_url = f"https://vk.com/id{user_id}"
        else:
            profile_url = source_url

        birth_date = self._clean_text(user_data.get("bdate"))
        age = self._calculate_age_from_birth_date(birth_date)
        city = self._extract_dict_title(user_data.get("city"))
        country = self._extract_dict_title(user_data.get("country"))
        hometown = self._clean_text(user_data.get("home_town"))
        status = self._clean_text(user_data.get("status"))
        workplaces = self._extract_workplaces(user_data)

        return {
            "url": profile_url,
            "full_name": full_name or screen_name or str(user_id),
            "screen_name": screen_name,
            "city": city,
            "country": country,
            "hometown": hometown,
            "gender": self._map_gender(user_data.get("sex")),
            "birth_date": birth_date or None,
            "age": age,
            "status": status,
            "workplaces": workplaces,
        }

    def _extract_workplaces(self, user_data: Dict[str, object]) -> List[str]:
        workplaces: List[str] = []

        occupation = user_data.get("occupation")
        if isinstance(occupation, dict):
            occupation_name = self._clean_text(occupation.get("name"))
            if occupation_name:
                workplaces.append(occupation_name)

        career = user_data.get("career")
        if isinstance(career, list):
            for item in career:
                if not isinstance(item, dict):
                    continue
                company = self._clean_text(item.get("company"))
                if company:
                    workplaces.append(company)

        return list(dict.fromkeys(workplaces))

    def _apply_profile_to_person(self, person: Person, profile: Dict[str, object]) -> None:
        city = profile.get("city")
        country = profile.get("country")
        hometown = profile.get("hometown")
        gender = profile.get("gender")
        birth_date = profile.get("birth_date")
        age = profile.get("age")

        if isinstance(city, str) and city:
            person.city = city
        if isinstance(country, str) and country:
            person.country = country
        if isinstance(hometown, str) and hometown:
            person.hometown = hometown
        if isinstance(gender, str) and gender:
            person.gender = gender
        if isinstance(birth_date, str) and birth_date:
            person.birth_date = birth_date
        if isinstance(age, int):
            person.age = age

    def _profile_score(
        self, profile: Dict[str, object], query_name: str, query_city: Optional[str]
    ) -> int:
        score = 0

        full_name = self._clean_text(profile.get("full_name")).lower()
        screen_name = self._clean_text(profile.get("screen_name")).lower()
        query_tokens = self.NAME_TOKEN_RE.findall(query_name.lower())

        for token in query_tokens:
            if token in full_name:
                score += 3
            elif token in screen_name:
                score += 1

        city = self._clean_text(profile.get("city")).lower()
        if query_city and city and query_city.lower() in city:
            score += 4

        if profile.get("birth_date"):
            score += 1
        if profile.get("gender"):
            score += 1

        return score

    def _build_profile_snippet(self, profile: Dict[str, object]) -> str:
        snippet_parts: List[str] = []

        gender = self._clean_text(profile.get("gender"))
        age = profile.get("age")
        birth_date = self._clean_text(profile.get("birth_date"))
        city = self._clean_text(profile.get("city"))
        country = self._clean_text(profile.get("country"))
        hometown = self._clean_text(profile.get("hometown"))
        status = self._clean_text(profile.get("status"))
        workplaces = profile.get("workplaces", [])

        if gender:
            snippet_parts.append(f"Пол: {gender}")
        if isinstance(age, int):
            snippet_parts.append(f"Возраст: {age}")
        elif birth_date:
            snippet_parts.append(f"Дата рождения: {birth_date}")
        if city:
            snippet_parts.append(f"Город: {city}")
        if country:
            snippet_parts.append(f"Страна: {country}")
        if hometown:
            snippet_parts.append(f"Родной город: {hometown}")
        if isinstance(workplaces, list) and workplaces:
            snippet_parts.append(f"Работа/учёба: {', '.join(workplaces[:2])}")
        if status:
            snippet_parts.append(f"Статус: {status[:80]}")

        return " | ".join(snippet_parts) if snippet_parts else "Публичный профиль VK."

    @staticmethod
    def _extract_dict_title(value: object) -> Optional[str]:
        if isinstance(value, dict):
            title = value.get("title")
            if title is not None:
                cleaned = VKModule._clean_text(title)
                return cleaned or None
        return None

    @staticmethod
    def _map_gender(sex_value: object) -> Optional[str]:
        if sex_value == 1:
            return "женский"
        if sex_value == 2:
            return "мужской"
        return None

    @staticmethod
    def _build_vk_search_url(name: str) -> str:
        return f"https://vk.com/search?c%5Bq%5D={quote_plus(name)}&c%5Bsection%5D=people"

    @staticmethod
    def _clean_text(value: object) -> str:
        if value is None:
            return ""
        return " ".join(html.unescape(str(value)).split())

    @staticmethod
    def _calculate_age_from_birth_date(birth_date: str) -> Optional[int]:
        parts = birth_date.split(".")
        if len(parts) != 3:
            return None

        try:
            day = int(parts[0])
            month = int(parts[1])
            year = int(parts[2])
            birth = date(year, month, day)
        except (TypeError, ValueError):
            return None

        today = date.today()
        age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))

        if age < 0 or age > 120:
            return None
        return age
