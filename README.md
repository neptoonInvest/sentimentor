
# SentiMentor by Neptoon Wealth

**One market. Four moods.**

SentiMentor is a free consumer application for discovering
international listed companies through four different
perspectives on the global stock market.

Senti + Mentor.

Your sentiment meets financial mathematics.

## Application

https://sentimentor.neptoonwealth.com

## The Four Market Moods

- Hyper — I don't want to miss out.
- Confident — I believe in the market.
- Cautious — I'm not entirely convinced.
- Afraid — I'm worried about the market.

## Consumer Experience

- 20 new portfolio combinations every trading day.
- Five portfolios per market mood.
- Five individual stocks per original portfolio.
- Swipe away individual holdings.
- Automatic weight recalibration.
- Short-term and long-term historical performance.
- Long-term equilibrium metrics.
- Current market sensitivity statistics.

No registration. No subscription. No trading.

## Mathematical Framework

Market sensitivity is estimated using OLS regressions
against an MSCI World ETF benchmark.

Regression windows:

- 20 trading days
- 50 trading days
- 100 trading days

Portfolio classification is based on weighted beta
and weighted standard errors of beta.

Long-term financial characteristics are calculated
using the existing Neptoon Wealth equilibrium framework.

## Data Architecture

SentiMentor combines three JSON data sources:

1. Market Mood portfolios and short-term daily history.
2. Neptoon instrument database and monthly history.
3. Neptoon long-term equilibrium assumptions.

## Technical Architecture

- HTML, CSS and JavaScript
- Python portfolio generation
- GitHub Actions daily automation
- GitHub Pages hosting
- EODHD market data
- Progressive Web App (PWA)

## Repository Structure

    neptoon-sentimentor/
    ├── index.html
    ├── README.md
    ├── manifest.json
    ├── sw.js
    ├── universe.json
    ├── market_mood.py
    ├── market_mood.json
    ├── icons/
    └── .github/
        └── workflows/
            └── update-market-mood.yml

## Design Identity

- Silver grey: #E5E9EE
- Content surfaces: #FAFBFC
- Primary typography: #25364B

Market mood colours:

- Hyper: #B77B45
- Confident: #4E79BD
- Cautious: #8296B1
- Afraid: #47855C

## Disclaimer

SentiMentor is an educational financial discovery tool.
It does not provide personalized investment advice
or recommendations to buy or sell securities.

Historical performance is not a reliable indicator
of future performance.

## Development Status

December 2026 — Initial development.

## Copyright

Copyright © 2026 Neptoon ApS.
All rights reserved.

https://www.neptoonwealth.com
