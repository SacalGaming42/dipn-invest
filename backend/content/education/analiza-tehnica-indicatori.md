# Analiză tehnică: RSI, MACD și medii mobile

## Ce este analiza tehnică?

Analiza tehnică studiază **prețurile și volumele istorice** pentru a anticipa mișcările viitoare. Premisa: tot ceea ce se știe despre o companie se reflectă deja în preț; pattern-urile de preț tind să se repete.

Folosită corect, analiza tehnică ajută la **timing-ul** intrărilor și ieșirilor din poziții — nu la selectarea companiilor (aceasta e treaba analizei fundamentale).

## 1. Medii Mobile (Moving Averages — MA)

### Simple Moving Average (SMA)
Media aritmetică a prețurilor de închidere din ultimele N zile.

- **SMA20** — tendința pe termen scurt (4 săptămâni)
- **SMA50** — tendința pe termen mediu
- **SMA200** — tendința pe termen lung (un an de tranzacționare)

### Cum să le folosești
**Prețul peste SMA200 = trend bullish pe termen lung.** Majoritatea trader-ilor folosesc SMA200 ca filtru: cumpără doar companii cu prețul peste SMA200.

**Golden Cross:** SMA50 trece peste SMA200 de jos în sus → semnal puternic bullish.  
**Death Cross:** SMA50 trece sub SMA200 → semnal bearish.

### Exemplu BVB
Dacă TLV tranzacționează la 29 RON și SMA200 este la 26 RON → tendință pozitivă pe termen lung.

### EMA (Exponential Moving Average)
Similar cu SMA, dar acordă mai multă greutate datelor recente. EMA12 și EMA26 sunt folosite în calculul MACD.

## 2. RSI (Relative Strength Index)

**Formula:** RSI = 100 – (100 / (1 + RS)), unde RS = media creșterilor / media scăderilor pe N perioade (standard: 14 zile).

**Valori:** De la 0 la 100.

### Interpretare clasică
- **RSI > 70** → supracumpărat (overbought) → posibilă corecție în jos
- **RSI < 30** → supravândut (oversold) → posibil rebound
- **RSI 40-60** → zonă neutră

### La BVB
RSI sub 30 pe acțiunile lichide (TLV, SNP, SNG) poate fi o oportunitate de cumpărare în contextul unui uptrend pe termen lung. Dar: o acțiune poate rămâne în zona supravândut mult timp dacă fundamentalele companiei s-au deteriorat.

### Divergența RSI
**Bullish divergence:** Prețul formează minime noi, dar RSI formează minime mai înalte → moment de slăbire a trendului descendent, posibil revers.

## 3. MACD (Moving Average Convergence Divergence)

**Componentele MACD:**
- **Linia MACD** = EMA12 – EMA26
- **Linia Signal** = EMA9 aplicată pe linia MACD
- **Histograma** = diferența dintre MACD și Signal

### Semnale de tranzacționare

**Crossover bullish:** Linia MACD trece peste linia Signal → semnal de cumpărare.  
**Crossover bearish:** Linia MACD trece sub linia Signal → semnal de vânzare.

**Zero crossover:** MACD trece de la negativ la pozitiv → confirmare a unui nou trend ascendent.

**Histograma:** Barele pozitive și în creștere = impuls bullish; barele negative și în scădere = impuls bearish.

## 4. Benzile Bollinger (Bollinger Bands)

Trei linii: SMA20 ± 2 deviații standard.

- Prețul atingând **banda superioară** → posibil supracumpărat
- Prețul atingând **banda inferioară** → posibil supravândut
- **Îngustarea benzilor** (squeeze) → volatilitate scăzută urmată adesea de o mișcare puternică

## 5. Niveluri Fibonacci

Bazate pe succesiunea Fibonacci, identifică niveluri potențiale de suport și rezistență:
- **38.2%, 50%, 61.8%** retracement sunt cele mai urmărite

Funcționează ca self-fulfilling prophecy: mulți traderi urmăresc aceleași niveluri, deci prețul reacționează la ele.

## Cum combini indicatorii

**Nu suprapune prea mulți indicatori** — ajungi la analiză paralelă și confuzie.

O abordare simplă și eficientă:
1. **Trend:** Prețul față de SMA200 (este în uptrend sau downtrend?)
2. **Impuls:** RSI (este supravândut sau supracumpărat?)
3. **Entry timing:** MACD crossover pentru confirmare

Exemplu de regulă: Cumpăr TLV dacă: (1) prețul > SMA200 + (2) RSI < 45 + (3) MACD crossover bullish.

## Limite ale analizei tehnice

- Funcționează mai bine pe piețe cu lichiditate ridicată
- La BVB, acțiunile mici pot genera semnale false din cauza volumelor reduse
- Nu poate anticipa evenimentele imprevizibile (știri, crize)
- **Backwards-looking** — indicatorii confirmă, nu prezic cu certitudine

Analiza tehnică este un instrument de **gestiune a probabilităților**, nu de certitudini.
