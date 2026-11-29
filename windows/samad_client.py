import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

import requests
import urllib3
from bs4 import BeautifulSoup

# Suppress warnings when falling back on networks with incomplete SSL chains
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOGIN_URL = "https://stu.iust.ac.ir/"
PANEL_PATH = "/nurture/user/multi/reserve/showPanel.rose"
TIMEOUT_SECONDS = 25
WEEKDAYS = [
    "Saturday",
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
]

DEFAULT_SELFS = [
    ("29", "مکمل رستوران آزاد1(دهکده خلاقیت ویونا) - 29"),
    ("1", "غذاخوری برادران مرکزی - 1"),
    ("10", "غذاخوری یاس (خواهران)(خان پاشا) - 10"),
    ("38", "کلین فود (cleanfood) - 38"),
    ("41", "کافه تریای کاله - 41"),
    ("18", "کافه تریای3 (آنتراکت فود) - 18"),
    ("19", "کافه تریای 5(بوستان حضرت معصومه(س)) - 19"),
    ("32", "غذا خوری آزاد 2 (خواهران) - 32"),
    ("31", "کافه تریای یاس خواهران2 - 31"),
]


@dataclass
class DayStatus:
    day_name: str
    jalali_date: str
    status: str  # "OK", "FAILED", "DISABLED", "EMPTY", "OPEN"
    detail: str
    cb_name: str | None = None
    cb_val: str = "true"
    cb_fee: int = 0
    options_count: int = 0


@dataclass
class CycleResult:
    overall_status: str
    banner_status: str
    server_message: str
    days: list[DayStatus] = field(default_factory=list)
    self_options: list[tuple[str, str]] = field(default_factory=list)
    credit: int | None = None


class SamadClient:
    def __init__(self, on_log=None, on_meta_updated=None):
        self.on_log = on_log or (lambda msg: None)
        self.on_meta_updated = on_meta_updated or (lambda selfs, credit: None)
        self.session = requests.Session()
        self.session.verify = False  # Works reliably across all Windows networks/SSL chains
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0"
                ),
                "Accept-Language": "fa-IR,fa;q=0.9,en-US;q=0.8,en;q=0.7",
            }
        )
        self.last_base_url = LOGIN_URL

    def _is_logged_in(self, soup: BeautifulSoup) -> bool:
        if soup.find("input", id="username"):
            return False
        return bool(soup.find(id="mega-menu-1") or soup.find(id="selfId"))

    def _get_banner_info(self, soup: BeautifulSoup) -> tuple[str, str]:
        err_els = soup.select("#errorMessages, .messages-container .error")
        if err_els:
            text = " | ".join(el.get_text(" ", strip=True) for el in err_els if el.get_text(strip=True))
            return "error", text

        ok_els = soup.select("#successMessages, .messages-container .message, .messages-container .success")
        if ok_els:
            text = " | ".join(el.get_text(" ", strip=True) for el in ok_els if el.get_text(strip=True))
            return "success", text

        container = soup.select_one(".messages-container")
        if container:
            text = container.get_text(" ", strip=True)
            if text:
                return "info", text

        return "none", ""

    def login(self, username: str, password: str) -> str:
        self.on_log("[1/6] Opening login page...")
        resp = self.session.get(LOGIN_URL, timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        if self._is_logged_in(soup):
            self.on_log("Already logged in.")
            self.last_base_url = resp.url
            return resp.url

        login_form = soup.find("form", attrs={"name": "loginForm"}) or soup.find("form")
        if not login_form:
            raise RuntimeError("Login form not found.")

        action = urljoin(resp.url, login_form.get("action", "/j_security_check"))
        payload = {}
        for inp in login_form.find_all("input"):
            name = inp.get("name")
            if not name:
                continue
            if inp.get("type", "").lower() == "hidden":
                payload[name] = inp.get("value", "")

        payload["username"] = username
        payload["password"] = password

        self.on_log("[2/6] Submitting login credentials...")
        login_resp = self.session.post(
            action,
            data=payload,
            headers={"Referer": resp.url},
            allow_redirects=True,
            timeout=TIMEOUT_SECONDS,
        )
        login_resp.raise_for_status()
        login_soup = BeautifulSoup(login_resp.text, "html.parser")

        if not self._is_logged_in(login_soup):
            err_divs = login_soup.select("form[name='loginForm'] div[style*='red']")
            err_text = " | ".join(d.get_text(strip=True) for d in err_divs if d.get_text(strip=True))
            _, banner_msg = self._get_banner_info(login_soup)
            details = err_text or banner_msg or "Check username or password"
            raise RuntimeError(f"Login failed: {details}")

        self.on_log("Login successful!")
        self.last_base_url = login_resp.url
        return login_resp.url

    def _build_res_form_payload(self, form, method_button_name: str) -> tuple[str, dict]:
        action = form.get("action", "/nurture/user/multi/reserve/reserve.rose")
        payload = {}
        checked_count_names: set[str] = set()

        for inp in form.find_all("input"):
            name = inp.get("name")
            if not name or inp.has_attr("disabled"):
                continue
            itype = inp.get("type", "text").lower()

            if itype in ("submit", "button", "image", "reset"):
                continue
            elif itype == "checkbox":
                if inp.has_attr("checked"):
                    payload[name] = inp.get("value", "true")
                    if name.endswith(".selected"):
                        checked_count_names.add(name.replace(".selected", ".selectedCount"))
            elif itype == "radio":
                if inp.has_attr("checked"):
                    payload[name] = inp.get("value", "on")
            else:
                payload[name] = inp.get("value", "")

        for sel in form.find_all("select"):
            name = sel.get("name")
            if not name:
                continue
            if sel.has_attr("disabled") and name not in checked_count_names:
                continue
            selected_opt = sel.find("option", selected=True) or sel.find("option")
            if selected_opt is not None:
                payload[name] = selected_opt.get("value", "")

        payload[method_button_name] = "Submit"
        return action, payload

    def _get_current_self_id(self, form) -> str:
        hidden = form.find("input", id="selfHiddenId")
        if hidden and hidden.get("value", "").strip():
            return hidden["value"].strip()
        sel = form.find("select", id="selfId")
        if sel:
            opt = sel.find("option", selected=True)
            if opt:
                return opt.get("value", "").strip()
        return ""

    def _parse_self_options(self, form) -> list[tuple[str, str]]:
        sel = form.find("select", id="selfId")
        if not sel:
            return []
        result = []
        for opt in sel.find_all("option"):
            sid = opt.get("value", "").strip()
            sname = opt.get_text(strip=True)
            if sid and sname:
                result.append((sid, sname))
        return result

    def _parse_credit(self, soup: BeautifulSoup) -> int | None:
        credit_el = soup.find(id="creditId")
        if not credit_el:
            return None
        digits = re.sub(r"[^\d-]", "", credit_el.get_text(strip=True))
        return int(digits) if digits else None

    def _parse_checkbox_fee(self, cb) -> int:
        onclick = cb.get("onclick", "")
        m = re.search(r"enableDisableNumber(?:ForFreeFood)?\([^,]+,\s*[^,]+,\s*'(\d+)'", onclick)
        return int(m.group(1)) if m else 0

    def _inspect_week_lunch_table(self, form) -> list[DayStatus]:
        header_tr = None
        for tr in form.find_all("tr"):
            if tr.find("th", recursive=False):
                header_tr = tr
                break

        if not header_tr:
            return []

        header_cells = header_tr.find_all(["th", "td"], recursive=False)
        lunch_col_idx = 2
        for idx, cell in enumerate(header_cells):
            if cell.find(attrs={"mtid": "2"}):
                lunch_col_idx = idx
                break

        day_rows = header_tr.find_next_siblings("tr")
        results = []

        for row_idx, row in enumerate(day_rows):
            cells = row.find_all("td", recursive=False)
            if len(cells) <= lunch_col_idx:
                continue

            day_name = WEEKDAYS[row_idx] if row_idx < len(WEEKDAYS) else f"Day-{row_idx + 1}"
            date_div = cells[0].find("div")
            jalali_date = date_div.get_text(strip=True) if date_div else "----/--/--"
            lunch_cell = cells[lunch_col_idx]

            checkboxes = []
            for inp in lunch_cell.find_all("input"):
                itype = inp.get("type", "").lower()
                iname = inp.get("name", "")
                if itype == "checkbox" and iname.startswith("userWeekReserves") and iname.endswith(".selected"):
                    checkboxes.append(inp)

            if checkboxes:
                if any(cb.has_attr("checked") for cb in checkboxes):
                    results.append(DayStatus(day_name, jalali_date, "OK", "Already reserved"))
                else:
                    first_cb = checkboxes[0]
                    chosen = first_cb if not first_cb.has_attr("disabled") else next(
                        (cb for cb in checkboxes if not cb.has_attr("disabled")), None
                    )
                    if chosen is not None:
                        results.append(
                            DayStatus(
                                day_name=day_name,
                                jalali_date=jalali_date,
                                status="OPEN",
                                detail="Open",
                                cb_name=chosen.get("name"),
                                cb_val=chosen.get("value", "true"),
                                cb_fee=self._parse_checkbox_fee(chosen),
                                options_count=len(checkboxes),
                            )
                        )
                    else:
                        results.append(DayStatus(day_name, jalali_date, "DISABLED", "Checkbox disabled"))
            else:
                cell_text = lunch_cell.get_text(strip=True).replace("\xa0", "").strip()
                if cell_text:
                    results.append(DayStatus(day_name, jalali_date, "OK", "Already reserved"))
                else:
                    results.append(DayStatus(day_name, jalali_date, "EMPTY", "No food option"))

        return results

    def check_and_reserve_next_week(self, username: str, password: str, target_self_id: str) -> CycleResult:
        panel_url = urljoin(self.last_base_url, PANEL_PATH)
        self.on_log("[3/6] Opening reservation panel...")
        resp = self.session.get(panel_url, timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        if not self._is_logged_in(soup):
            self.on_log("Session expired. Re-logging in...")
            new_base = self.login(username, password)
            panel_url = urljoin(new_base, PANEL_PATH)
            resp = self.session.get(panel_url, timeout=TIMEOUT_SECONDS)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

        self.last_base_url = resp.url
        form = soup.find("form", id="resFinalform")
        if not form:
            raise RuntimeError("Reservation form not found.")

        latest_selfs = self._parse_self_options(form)
        latest_credit = self._parse_credit(soup)
        if latest_selfs or latest_credit is not None:
            self.on_meta_updated(latest_selfs, latest_credit)

        # Select target self if needed
        if self._get_current_self_id(form) != target_self_id:
            if not any(sid == target_self_id for sid, _ in latest_selfs):
                msg = f"Self ID {target_self_id} not found in dropdown."
                self.on_log(f"Error: {msg}")
                return CycleResult(f"FAILED ({msg})", "error", msg, [], latest_selfs, latest_credit)

            self.on_log(f"[4/6] Selecting self ID {target_self_id}...")
            action_path, payload = self._build_res_form_payload(form, "method:showPanel")
            payload["selectedSelfDefId"] = target_self_id
            payload["selectedSelfDefIdCombo"] = target_self_id
            resp = self.session.post(
                urljoin(resp.url, action_path),
                data=payload,
                headers={"Referer": resp.url},
                allow_redirects=True,
                timeout=TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            form = soup.find("form", id="resFinalform")
            if not form:
                raise RuntimeError("Form missing after selecting self.")

            latest_credit = self._parse_credit(soup) or latest_credit
            updated_selfs = self._parse_self_options(form)
            if updated_selfs:
                latest_selfs = updated_selfs
            self.on_meta_updated(latest_selfs, latest_credit)

        # Switch to Next Week
        self.on_log("[5/6] Switching to Next Week...")
        action_path, payload = self._build_res_form_payload(form, "method:showNextWeek")
        resp = self.session.post(
            urljoin(resp.url, action_path),
            data=payload,
            headers={"Referer": resp.url},
            allow_redirects=True,
            timeout=TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        form = soup.find("form", id="resFinalform")
        if not form:
            raise RuntimeError("Form missing after switching to next week.")

        # Re-select target self on next week if reset
        if self._get_current_self_id(form) != target_self_id:
            next_selfs = self._parse_self_options(form)
            if next_selfs:
                latest_selfs = next_selfs
            if not any(sid == target_self_id for sid, _ in latest_selfs):
                b_status, b_msg = self._get_banner_info(soup)
                msg = f"Self ID {target_self_id} unavailable for next week."
                self.on_log(msg)
                if b_msg:
                    self.on_log(f"Server ({b_status}): {b_msg}")
                return CycleResult("NO PROGRAM", b_status, b_msg or msg, [], latest_selfs, latest_credit)

            self.on_log(f"Re-selecting self ID {target_self_id} for next week...")
            action_path, payload = self._build_res_form_payload(form, "method:showPanel")
            payload["selectedSelfDefId"] = target_self_id
            payload["selectedSelfDefIdCombo"] = target_self_id
            resp = self.session.post(
                urljoin(resp.url, action_path),
                data=payload,
                headers={"Referer": resp.url},
                allow_redirects=True,
                timeout=TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            form = soup.find("form", id="resFinalform")

        latest_credit = self._parse_credit(soup) or latest_credit
        self.on_meta_updated(latest_selfs, latest_credit)
        self.last_base_url = resp.url

        self.on_log("[6/6] Inspecting next week's lunch schedule...")
        before_rows = self._inspect_week_lunch_table(form)
        before_status, before_msg = self._get_banner_info(soup)

        if not before_rows:
            msg = "No meal schedule defined for next week yet."
            self.on_log(msg)
            if before_msg:
                self.on_log(f"Server ({before_status}): {before_msg}")
            return CycleResult("NO PROGRAM", before_status, before_msg or msg, [], latest_selfs, latest_credit)

        open_rows = [r for r in before_rows if r.status == "OPEN" and r.cb_name]
        if not open_rows:
            self.on_log("No new open lunch slots found.")
            if before_msg:
                self.on_log(f"Server ({before_status}): {before_msg}")
            return CycleResult(
                "NO ACTION (All resolved/empty)",
                before_status,
                before_msg or "Checked successfully; no open slots.",
                before_rows,
                latest_selfs,
                latest_credit,
            )

        # Prepare final reserve POST
        action_path, payload = self._build_res_form_payload(form, "method:doReserve")
        payload["selectedSelfDefId"] = target_self_id

        free_rest_el = form.find("input", id="freeRestaurant")
        is_free_rest = (free_rest_el.get("value", "").lower() == "true") if free_rest_el else False
        total_fee = 0
        attempted_dates = set()

        for row in open_rows:
            cb_name = row.cb_name
            count_name = cb_name.replace(".selected", ".selectedCount")
            payload[cb_name] = row.cb_val

            count_sel = form.find("select", attrs={"name": count_name})
            qty = "1"
            if count_sel:
                opt = count_sel.find("option", selected=True) or count_sel.find("option")
                if opt:
                    qty = opt.get("value", "1") or "1"
            payload[count_name] = qty

            if not is_free_rest:
                total_fee += row.cb_fee * int(qty)

            attempted_dates.add(row.jalali_date)
            note = " (menu #1 picked)" if row.options_count > 1 else ""
            self.on_log(f"  + Prepared {row.day_name} ({row.jalali_date}){note}")

        if latest_credit is not None:
            remain_credit = latest_credit - total_fee
            payload["remainCredit"] = str(remain_credit)
            self.on_log(f"Credit: {latest_credit} -> {remain_credit} Rials (fee: {total_fee})")

        self.on_log(f"Submitting reservation for {len(attempted_dates)} day(s)...")
        after_resp = self.session.post(
            urljoin(resp.url, action_path),
            data=payload,
            headers={"Referer": resp.url},
            allow_redirects=True,
            timeout=TIMEOUT_SECONDS,
        )
        after_resp.raise_for_status()
        self.last_base_url = after_resp.url
        after_soup = BeautifulSoup(after_resp.text, "html.parser")

        final_credit = self._parse_credit(after_soup)
        if final_credit is None:
            final_credit = latest_credit
        self.on_meta_updated(latest_selfs, final_credit)

        after_status, after_msg = self._get_banner_info(after_soup)
        self.on_log(f"Server ({after_status}): {after_msg or 'No banner message'}")

        after_form = after_soup.find("form", id="resFinalform")
        after_rows = self._inspect_week_lunch_table(after_form) if after_form else []

        reserved_now = 0
        failed_now = 0
        final_days = []

        for row in after_rows:
            if row.jalali_date in attempted_dates:
                if row.status == "OK":
                    reserved_now += 1
                    self.on_log(f"  -> {row.day_name} ({row.jalali_date}): OK (Reserved!)")
                    final_days.append(DayStatus(row.day_name, row.jalali_date, "OK", "Reserved in this run!"))
                else:
                    failed_now += 1
                    self.on_log(f"  -> {row.day_name} ({row.jalali_date}): FAILED (Rejected / full)")
                    final_days.append(DayStatus(row.day_name, row.jalali_date, "FAILED", "Failed (rejected / capacity full)"))
            else:
                self.on_log(f"  -> {row.day_name} ({row.jalali_date}): {row.detail}")
                final_days.append(row)

        if after_status == "error" or failed_now > 0:
            overall = (
                f"PARTIAL ({reserved_now} ok, {failed_now} failed)"
                if reserved_now > 0
                else f"FAILED ({failed_now} rejected by server)"
            )
        elif after_status == "success" or reserved_now > 0:
            overall = f"SUCCESS ({reserved_now} day(s) reserved)"
        else:
            overall = "UNKNOWN"

        self.on_log(f"Result: {overall}")
        return CycleResult(overall, after_status, after_msg or overall, final_days, latest_selfs, final_credit)
