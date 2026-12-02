__author__ = 'TKTK'
__github__ = 'tktk'
__email__ = 'tdtk'

import re
import xml.etree.ElementTree as ET
from contextlib import AbstractContextManager
from datetime import date
from typing import Self

from bs4 import BeautifulSoup
from cloudscraper import CloudScraper
from tenacity import retry, retry_if_not_exception_type, stop_after_attempt, wait_exponential

from dtos import Result

REQUEST_TIMEOUT = 30
PRIZE_COUNTS = {
    'special-prize': 1,
    'prize1': 1,
    'prize2': 2,
    'prize3': 6,
    'prize4': 4,
    'prize5': 6,
    'prize6': 3,
    'prize7': 4,
}


class Crawler(AbstractContextManager['Crawler']):
    def __enter__(self) -> Self:
        self._http: CloudScraper = CloudScraper()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self._http.close()

    @staticmethod
    def _extract_prizes(soup: BeautifulSoup, css_class: str) -> list[int]:
        return [int(node.get_text(strip=True)) for node in soup.find_all(class_=css_class)]

    @staticmethod
    def _build_result(selected_date: date, prizes: dict[str, list[int]]) -> Result:
        for css_class, expected in PRIZE_COUNTS.items():
            values = prizes.get(css_class, [])
            if len(values) != expected:
                raise ValueError(f'Expected {expected} {css_class} prizes, got {len(values)}')

        return Result(
            date=selected_date,
            special=prizes['special-prize'][0],
            prize1=prizes['prize1'][0],
            prize2_1=prizes['prize2'][0],
            prize2_2=prizes['prize2'][1],
            prize3_1=prizes['prize3'][0],
            prize3_2=prizes['prize3'][1],
            prize3_3=prizes['prize3'][2],
            prize3_4=prizes['prize3'][3],
            prize3_5=prizes['prize3'][4],
            prize3_6=prizes['prize3'][5],
            prize4_1=prizes['prize4'][0],
            prize4_2=prizes['prize4'][1],
            prize4_3=prizes['prize4'][2],
            prize4_4=prizes['prize4'][3],
            prize5_1=prizes['prize5'][0],
            prize5_2=prizes['prize5'][1],
            prize5_3=prizes['prize5'][2],
            prize5_4=prizes['prize5'][3],
            prize5_5=prizes['prize5'][4],
            prize5_6=prizes['prize5'][5],
            prize6_1=prizes['prize6'][0],
            prize6_2=prizes['prize6'][1],
            prize6_3=prizes['prize6'][2],
            prize7_1=prizes['prize7'][0],
            prize7_2=prizes['prize7'][1],
            prize7_3=prizes['prize7'][2],
            prize7_4=prizes['prize7'][3],
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(min=1, max=5),
        retry=retry_if_not_exception_type(ValueError),
    )
    def _fetch_xoso_com_vn(self, selected_date: date) -> Result | None:
        url = f'https://xoso.com.vn/xsmb-{selected_date:%d-%m-%Y}.html'
        resp = self._http.get(url, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, 'lxml')
        prizes = {css_class: self._extract_prizes(soup, css_class) for css_class in PRIZE_COUNTS}
        if not any(prizes.values()):
            return None

        return self._build_result(selected_date, prizes)

    def _fetch_xskt_rss(self, selected_date: date) -> Result | None:
        url = 'https://xskt.com.vn/rss-feed/mien-bac-xsmb.rss'
        resp = self._http.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()

        root = ET.fromstring(resp.text)
        target_d_m = f'{selected_date:%d/%m}'

        for item in root.findall('.//item'):
            title = item.findtext('title') or ''
            if target_d_m not in title:
                continue

            desc = item.findtext('description') or ''
            patterns = {
                'special-prize': r'ĐB:\s*([\d\s-]+)',
                'prize1': r'(?:^|\n)1:\s*([\d\s-]+)',
                'prize2': r'(?:^|\n)2:\s*([\d\s-]+)',
                'prize3': r'(?:^|\n)3:\s*([\d\s-]+)',
                'prize4': r'(?:^|\n)4:\s*([\d\s-]+)',
                'prize5': r'(?:^|\n)5:\s*([\d\s-]+)',
                'prize6': r'(?:^|\n)6:\s*([\d\s-]+)',
                'prize7': r'(?:^|\n)7:\s*([\d\s-]+)',
            }
            prizes = {}
            for key, pattern in patterns.items():
                match = re.search(pattern, desc)
                prizes[key] = [int(n) for n in re.findall(r'\d+', match.group(1))] if match else []

            if any(prizes.values()):
                return self._build_result(selected_date, prizes)

        return None

    def fetch(self, selected_date: date) -> Result | None:
        try:
            result = self._fetch_xoso_com_vn(selected_date)
            if result is not None:
                return result
        except Exception as e:
            print(f'xoso.com.vn failed for {selected_date}: {e}')

        print(f'Switching to fallback source (xskt.com.vn RSS) for {selected_date}...')
        return self._fetch_xskt_rss(selected_date)
