# Tipuri de ordine bursiere: market, limit, stop

## Ce este un ordin bursier?

Un **ordin bursier** este instrucțiunea pe care o transmiți brokerului pentru a cumpăra sau vinde o anumită cantitate dintr-o acțiune. Tipul ordinului determină **la ce preț** și **în ce condiții** se execută tranzacția.

Alegerea tipului corect de ordin poate face diferența între o execuție bună și una nefavorabilă.

## 1. Ordinul Market (la prețul pieței)

**Ce face:** Cumpără sau vinde imediat la cel mai bun preț disponibil în piață.

**Avantaj:** Execuție garantată și rapidă.

**Dezavantaj:** Nu controlezi prețul exact. Pe acțiunile cu lichiditate mică de la BVB (ex: acțiunile AeRO), poți plăti mult mai mult decât prețul afișat — fenomen numit **slippage**.

**Când să folosești:** Dacă prețul exact contează mai puțin decât intrarea/ieșirea rapidă din poziție.

## 2. Ordinul Limit (la preț limitat)

**Ce face:** Cumperi la maxim prețul X sau vinzi la minim prețul Y. Dacă piața nu atinge acel preț, ordinul rămâne în așteptare.

**Exemplu BUY LIMIT:** Acțiunea TLV tranzacționează la 29,00 RON. Plasezi un ordin Limit Buy la 28,50 RON. Ordinul se execută doar dacă TLV scade la 28,50 sau mai jos.

**Exemplu SELL LIMIT:** Cumpăraseși TLV la 26,00 RON. Plasezi un ordin Limit Sell la 30,00 RON. Se execută dacă TLV urcă la 30,00.

**Avantaj:** Controlezi exact prețul de execuție.

**Dezavantaj:** Ordinul poate să nu se execute niciodată dacă prețul nu atinge limita.

**Când să folosești:** De preferat pentru acțiunile cu lichiditate medie sau mică, sau când ai un preț țintă clar.

## 3. Ordinul Stop (Stop Loss)

**Ce face:** Devine activ ca ordin market când prețul atinge un nivel prestabilit. Folosit pentru **a limita pierderea**.

**Exemplu:** Cumperi TLV la 28,00 RON. Plasezi un Stop Loss la 25,00 RON. Dacă TLV scade la 25,00, ordinul devine market și se execută la prețul disponibil.

**Riscul gap-ului:** Dacă acțiunea deschide direct la 23,00 RON (după vești proaste overnight), ordinul se execută la 23,00, nu la 25,00.

## 4. Ordinul Stop-Limit

**Ce face:** Combinație Stop + Limit. Când prețul atinge nivelul Stop, se plasează un ordin Limit (nu market).

**Avantaj:** Controlezi prețul minim de execuție.

**Dezavantaj:** Dacă piața cade rapid, ordinul poate rămâne neexecutat sub limită.

## Validitate (time in force)

- **Zi (Day):** ordinul expiră la închiderea sesiunii dacă nu s-a executat
- **GTC (Good Till Cancelled):** rămâne activ până se execută sau îl anulezi manual
- **IOC (Immediate or Cancel):** se execută imediat cât e posibil, restul se anulează
- **FOK (Fill or Kill):** se execută integral imediat sau se anulează complet

## Strategia practică pentru BVB

La BVB, **ordinele Limit sunt de preferat** pentru acțiunile cu lichiditate medie-mică. Piața este mai puțin lichidă decât NYSE sau Londra, iar spread-ul bid-ask (diferența dintre cel mai bun preț de cumpărare și vânzare) poate fi semnificativ.

Exemplu de spread pe AeRO: bid 4,20 RON / ask 4,50 RON → spread 7%. Un ordin market Buy se execută la 4,50, nu la 4,20.

## Concluzie

Înțelegerea tipurilor de ordine îți permite să intri și să ieși din poziții în condiții mai bune. Pe termen lung, economisirile din execuții mai bune se adună semnificativ.
