# DART filing title glossary

The `keyword` argument (`get_disclosures(keyword=...)`, CLI `krx-news dart -k`, MCP `recent_disclosures`) takes part of a Korean filing title. This page lists common title keywords with their English meaning. Every keyword appears in the titles of the 4,340 DART filings for the whole market from 2026-11-30 to 2026-12-07 (KST), the same range as `krx-news dart -k <keyword> -d 7`, and every example title was filed in that period (checked 2026-12-07).

[한국어](glossary.md) · [README](../README.en.md)

## Choosing a keyword

- A keyword only has to match part of the title. `자기주식` finds both `주요사항보고서(자기주식취득결정)` and `자기주식처분결과보고서`; use a longer keyword such as `자기주식취득` to narrow it down.
- Filing names are written without spaces (`주식등의대량보유상황보고서`). A spaced keyword such as `주식 소각` does not match `주식소각결정`.
- The middle dot in titles is `ㆍ` (U+318D, HANGUL LETTER ARAEA). The usual `·` (U+00B7) does not match it, so pick a part without the dot: `공급계약` rather than `단일판매ㆍ공급계약체결`.

## Common titles

### Shares and capital

| Title keyword | English | What it is |
|---|---|---|
| `유상증자` | Rights offering (paid-in capital increase) | New shares issued for cash. Example: `주요사항보고서(유상증자결정)` |
| `무상증자` | Bonus issue | New shares given to existing shareholders for free. Example: `주요사항보고서(무상증자결정)` |
| `감자` | Capital reduction | A decision to cut share capital (share consolidation or cancellation), and its completion. Example: `주요사항보고서(감자결정)` |
| `자기주식` | Treasury shares (buybacks and disposals) | Finds both buybacks and sales of the company's own shares. Example: `자기주식취득결과보고서` |
| `자기주식취득` | Share buyback | A decision to buy back shares (directly or through a trust contract), and the result report. Example: `주요사항보고서(자기주식취득결정)` |
| `자기주식처분` | Treasury share disposal | A decision to sell or hand over treasury shares, and the result report. Example: `주요사항보고서(자기주식처분결정)` |
| `주식소각` | Share cancellation | Retiring shares to reduce the share count. Example: `주식소각결정` |
| `전환사채` | Convertible bonds (CB) | Bonds convertible into shares at a set price: issuance, early repurchase and resale. Example: `주요사항보고서(전환사채권발행결정)` |
| `신주인수권부사채` | Bonds with warrants (BW) | Bonds that carry the right to buy new shares at a set price. Example: `신주인수권부사채(해외신주인수권부사채포함)발행후만기전사채취득 (제4회차)` |
| `교환사채` | Exchangeable bonds (EB) | Bonds exchangeable for shares the issuer holds (its own or another company's). Example: `교환사채(해외교환사채포함)발행후만기전사채취득` |
| `전환청구권행사` | Exercise of conversion rights | Convertible bonds or convertible preferred shares turned into common shares. Example: `전환청구권행사` |
| `전환가액의조정` | Conversion price adjustment (refixing) | The conversion price of convertible bonds is reset, for example after a share price fall. Example: `전환가액의조정` |
| `주식매수선택권` | Stock options | Stock options for executives and employees: grants and exercises. Example: `주식매수선택권부여에관한신고` |

### Business and deals

| Title keyword | English | What it is |
|---|---|---|
| `공급계약` | Single sales or supply contract | A sales or supply contract above a set share of recent revenue. Example: `단일판매ㆍ공급계약체결` |
| `타법인주식` | Acquisition or disposal of shares in another company | Buying or selling shares or equity stakes in another company. Example: `타법인주식및출자증권취득결정` |
| `신규시설투자` | New facility investment | A decision to invest in new plants or equipment. Example: `신규시설투자등` |
| `유형자산` | Acquisition or disposal of tangible assets | Buying or selling land, buildings or equipment. Example: `유형자산취득결정` |
| `합병` | Merger | A decision to merge with another company, and the report after it closes. Example: `주요사항보고서(회사합병결정)` |
| `영업양도` | Business transfer | A decision to sell a business unit to another company. Example: `주요사항보고서(영업양도결정)` |
| `채무보증` | Debt guarantee | A decision to guarantee another company's debt, often an affiliate's. Example: `타인에대한채무보증결정` |

### Earnings, IR and dividends

| Title keyword | English | What it is |
|---|---|---|
| `잠정` | Preliminary earnings | Revenue and operating profit announced before the books are closed. Example: `연결재무제표기준영업(잠정)실적(공정공시)` |
| `기업설명회` | Investor relations (IR) event | Notice of an IR event, and its outcome. Example: `기업설명회(IR)개최` |
| `기업가치제고계획` | Corporate value-up plan | A value-up plan with targets such as shareholder returns and capital efficiency. Example: `기업가치제고계획(자율공시)` |
| `배당` | Dividend | Cash, in-kind and stock dividend decisions, record dates and ex-dividend notices. Example: `현금ㆍ현물배당결정` |

### Shareholders and governance

| Title keyword | English | What it is |
|---|---|---|
| `대량보유` | Large shareholding report (5% rule) | Holdings and changes reported by investors who own 5% or more. Example: `주식등의대량보유상황보고서(일반)` |
| `소유상황보고서` | Insider ownership report | Executives and major shareholders reporting their holdings in the company and changes to them. Example: `임원ㆍ주요주주특정증권등소유상황보고서` |
| `최대주주변경` | Change of largest shareholder | The largest shareholder changes; also finds share sale or pledge contracts that change or could change it. Example: `최대주주변경` |
| `소유주식변동` | Change in the largest shareholder's holdings | Changes in shares held by the largest shareholder and related parties. Example: `최대주주등소유주식변동신고서` |
| `주주총회` | Shareholders' meeting | Calls, notices and results of annual and extraordinary meetings. Example: `주주총회소집공고` |
| `대표이사` | CEO change | A change of representative director (CEO). Example: `대표이사변경` |

### Periodic reports and offerings

| Title keyword | English | What it is |
|---|---|---|
| `사업보고서` | Annual report | The yearly report on the business and financials. Example: `사업보고서 (2025.12)` |
| `반기보고서` | Half-year report | The half-year periodic report. Example: `반기보고서 (2026.09)` |
| `분기보고서` | Quarterly report | The first- and third-quarter periodic reports. Example: `분기보고서 (2026.09)` |
| `감사보고서` | Audit report | The external auditor's report. Example: `감사보고서 (2025.12)` |
| `증권신고서` | Registration statement | Filed before a public offering of shares or bonds. Example: `증권신고서(지분증권)` |
| `투자설명서` | Prospectus | The document given to investors who subscribe to a public offering. Example: `투자설명서` |

### Exchange notices and red flags

| Title keyword | English | What it is |
|---|---|---|
| `조회공시` | Exchange inquiry and reply | The exchange asks about a sharp price move or a rumor, and the company replies. Example: `조회공시요구(현저한시황변동)에대한답변(미확정)` |
| `풍문` | Response to rumors or reports | The company's response to a press report or rumor. Example: `풍문또는보도에대한해명(미확정)` |
| `매매거래정지` | Trading halt | Trading in the shares suspended or resumed. Example: `매매거래정지및정지해제(중요내용공시)` |
| `관리종목` | Administrative issue designation | Designation, or warning of designation, as an administrative issue (a delisting risk flag). Example: `기타시장안내(관리종목지정우려종목)` |
| `불성실공시` | Unfaithful disclosure designation | The exchange designates, or gives notice it will designate, a company that reversed or changed a disclosure. Example: `불성실공시법인지정 (공시번복)` |
| `횡령` | Embezzlement or breach of trust | Suspected or confirmed embezzlement or breach of trust. Example: `횡령ㆍ배임혐의발생` |
| `소송` | Litigation | Lawsuits filed and rulings, such as claims above a set amount or disputes over control of the company. Example: `소송등의제기ㆍ신청(일정금액이상의청구)` |

### Title structure and tags

| Title keyword | English | What it is |
|---|---|---|
| `주요사항보고서` | Material event report | The report on major decisions such as share issues, bond issues and mergers, filed with the Financial Services Commission; the decision is in the parentheses. Example: `주요사항보고서(유상증자결정)` |
| `공정공시` | Fair disclosure | Information given to some parties (forecasts, preliminary results) disclosed to all investors at once. Example: `영업(잠정)실적(공정공시)` |
| `자율공시` | Voluntary disclosure | Disclosed by the company without being required to. Example: `기타경영사항(자율공시)` |

## Correction and attachment markers

A leading `[기재정정]`, `[첨부정정]` or `[첨부추가]` marks a filing that amends or adds to an earlier one: `[기재정정]` corrects the content, `[첨부정정]` corrects an attached document, and `[첨부추가]` adds one. It is the same event filed again, not a new one, so feeding these into alerts or backtest signals counts one event two or more times. That is why `get_disclosures`, `krx-news dart` and the MCP `recent_disclosures` tool leave out, by default, filings whose title starts with one of `CORRECTION_MARKERS` (`[기재정정]`, `[첨부정정]`, `[첨부추가]`, `[정정]`), and record the flag in `Disclosure.is_correction`. Pass `include_corrections=True` (CLI `--corrections`) to see the amendments too. Corrections are common: in the seven days above, 630 of the 4,340 filings started with `[기재정정]`, most often `[기재정정]단일판매ㆍ공급계약체결` (92). Markers that are not in this list, such as `[발행조건확정]` (the final terms of a registration statement), are kept.
