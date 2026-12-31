<!-- Desk research for SAS formats, column attributes, constraints and other lineage tools (issue #213), 2026-12-23. Public sources only. SAS pages are the 9.4 formats reference and the 9.3 (some 9.2) editions of the other books. -->

# A SAS format states a kind, and a plain copy carries it

SAS stores numbers and text, and a format is what shows a number as a date. [A SAS date is a count of days from 1 January 1960, a datetime a count of seconds from then, and a time a count of seconds since midnight](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a002200738.htm). [A format never changes or cuts the stored value](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n134ahpcz8murvn1x7went6p2czo.htm). The kind of a column is therefore what its format says the number is: it cannot be read from the storage type.

## The table in #209

Its rows hold. `DTDATE9.` is datetime: [it takes a datetime value and writes only the date](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1wi7cnt9ozjwan1gl0397h6b0n1.htm). `BEST.` is none: [it is what SAS uses when no format is given](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1fum54c93f8r0n1wrs5mrb05nzi.htm). Three things it does not say:

1. **The name does not give the kind.** `E8601DN.`, `B8601DN.`, `DTMONYY.`, `DTYEAR.` look like date formats and take a datetime. `YEAR.`, `MONTH.`, `QTR.`, `DAY.` print a number or a name and take a date. Match whole names from the tables below, never a prefix.
2. **`TOD.` and `TIMEAMPM.` take a time or a datetime.** The format alone does not say which. State no kind.
3. **A user-made format can be a date format.** [`PICTURE` with `DATATYPE=DATE`, `TIME` or `DATETIME`](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/p0n990vq8gxca6n1vnsracr6jp2c.htm) formats such a value, and [`VALUE` can hand values on to a SAS format such as `[date9.]`](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/p1upn25lbfo6mkn1wncu4dyh9q91.htm). "None" stays the safe answer unless the `PROC FORMAT` is read.

## Reading a format name

[The form is `<$>name<w>.<d>`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n134ahpcz8murvn1x7went6p2czo.htm): `$` marks a character format, `w` is the width, `d` the decimals shown, and every format has a period. A user-made format name [cannot be the name of a SAS format and cannot end in a number](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/p1upn25lbfo6mkn1wncu4dyh9q91.htm), so trailing digits are always the width. A name in no table here is user-made or unknown: kind none. SAS lists its formats [by category](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0p2fmevfgj470n17h4k9f27qjag.htm) (character, date and time, ISO 8601, numeric).

## Formats that take a date: kind date

Each writes a SAS date value. The last column is what a reader sees, not what is stored.

| Formats | Shown value |
|---|---|
| [`DATE`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n16vcb736tge20n1ex3yxx49fzqa.htm), [`DDMMYY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1o9q2mkgoey0sn1uegfwwnm2xwi.htm), [`MMDDYY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n08s3dzq3m0shgn12gtwgdralakv.htm), [`YYMMDD`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n00fxkkwqijasxn1580tkw8mh5ob.htm), [`MONYY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1anshj9oarqccn15eulfy9mnszl.htm) | day, month, year in various orders. `MONYY` drops the day. A narrow `YYMMDD` or `DDMMYY` drops parts |
| [`MMDDYYx`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1og22ny80wqj5n1a1oxayemz4bt.htm), [`YYMMDDx`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0iptsg6780kzfn1k5f0b8s7k7dq.htm), `DDMMYYx` (by its name; its own page was not opened) | the same with a chosen separator |
| [`WEEKDATE`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1rib2891qxd4yn18x1myfkmxeet.htm), [`WEEKDATX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0jbzb4y706jq9n15iqplocy5wl2.htm), [`WORDDATE`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0ls13my9ksj76n13qptgimvjm5u.htm), [`WORDDATX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1ujdf0ufffx7tn1sfe2jz3g1dew.htm) | the date in words |
| [`JULIAN`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0f7u4z8iuaoygn183i6q1yc49xb.htm), [`JULDAY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0rzo1ok9zk0x4n1oz50uf9a5jle.htm), [`PDJULG`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1gtaebcye6hpan1g6lcq2bj6580.htm), [`PDJULI`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1u0r4ny31nok1n1vt596mzoahoz.htm) | Julian day forms |
| [`DAY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0t661rx9jt6o8n1gk5byfony2ba.htm), [`DOWNAME`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p16z3pt9h9fdn6n1sxv7lzei34gp.htm), [`WEEKDAY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0gkdqsr057n5bn1rpih6w7fbp9l.htm), [`MONTH`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0y2h9jc47xgm6n1vdf740cj3tou.htm), [`MONNAME`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0jbl63yy0tktzn1a5hgn7kadtrg.htm), [`QTR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0mupey76zmd4sn15y96a03lrumz.htm), [`QTRR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1tme300o05i9gn1lj4b25uxln45.htm), [`YEAR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0jwqba6i1r0j1n1xe9ovnn0pamr.htm) | one part of the date only |
| [`MMYY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0sjxveul80l43n1jgmjvknwkblb.htm), [`MMYYx`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n19j5sob71nsa0n1lw9h53q3tfex.htm), [`YYMM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0fb4qveq3tmudn1bgdbhlpq9kto.htm), [`YYMON`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n034oiwruo112vn13pv8js0i4nca.htm), [`YYQ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n02xxe6d9bgflsn18ee7qaachzaw.htm), [`YYQx`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p024gsdcagozdnn1se1nqs4rnwjl.htm), [`YYQR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p08njqz8qafltnn1t18rhdyhaw0e.htm), [`YYQRx`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0hji8yeptly28n1ht0aeu4agvg7.htm) | year with month or quarter |
| [`WEEKU`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1rvwomt04zrhcn1gm7auu5kzug8.htm), [`WEEKV`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p07rezhgdv34wtn1jih4ltebcoy9.htm), [`WEEKW`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1fg8h5vu3iuknn1jc178ar8e26r.htm) | week number |
| [`E8601DA`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1xn1ozuh3bpo6n180mtyrnssslh.htm), [`B8601DA`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n02xrjsprc4m96n1m3cim1h77ys1.htm) | ISO date, `yyyy-mm-dd` or `yyyymmdd` |

## Formats that take a datetime: kind datetime

| Formats | Shown value |
|---|---|
| [`DATETIME`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0av4h8lmnktm4n1i33et4wyz5yy.htm), [`DATEAMPM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p01glghg80jhpcn1m50nkjheylge.htm), [`MDYAMPM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0o3dznogps6ijn1so9wc441wvxx.htm) | date and time |
| [`DTDATE`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1wi7cnt9ozjwan1gl0397h6b0n1.htm), [`DTMONYY`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0b84w2ylz4givn13sgq4umehexc.htm), [`DTWKDATX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1sw0v1u8wdw4in1frrhvhd32hx6.htm), [`DTYEAR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0h7yad9hjgydgn1ijrkvzq8s7jy.htm), [`DTYYQC`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p08hb2dz40y2g8n1e6s0ydldy1nf.htm) | part of the date only |
| [`E8601DN`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0c419d4254oddn19koluiafrsel.htm), [`B8601DN`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p02h393zaodtrsn1o77meei2ytmn.htm) | ISO date only |
| [`E8601DT`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n03vr57gdozvean1klfaaa14c9c0.htm), [`B8601DT`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1vfxvbhrvzahjn1iciq1vruyc9d.htm) | ISO date and time, no zone |
| [`E8601DZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1nvxddoqjof57n1r6j02unvwm8o.htm), [`B8601DZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0oj2wmtfzslq6n0zhugt478vh81.htm), [`E8601DX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1v3byy0te7g9mn1fiwc8i9kmyd9.htm), [`B8601DX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1cnvsbn3g3mahn18pdyv52c2w2q.htm), [`E8601LX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0mdjwo8ilg8o4n166u2wvikqj3h.htm), [`B8601LX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n01hdr4it9llipn1h1s1ezz2pjg7.htm) | ISO date and time with a UTC offset. `DX` shifts the value to local time |

## Formats that take a time: kind time

| Formats | Shown value |
|---|---|
| [`TIME`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0b2xn5ovzhtjnn1db5g1gg64yhf.htm), [`HHMM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1ua95h5xc0p7kn1885c7ks5ftj1.htm), [`HOUR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1ajv0kbaa42vgn1ay7en84w8aev.htm), [`MMSS`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1he98c4kgap2yn1xeie1kcls11m.htm) | clock time, or a part or total of it |
| [`E8601TM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1qwz1m4sjx8uyn1r7vdxbp54dtd.htm), [`B8601TM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0bkpllvrw2c9tn169x84gkq68i5.htm) | ISO time |
| [`E8601TZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0zwce550r32van1fdd5yoixrk4d.htm), [`B8601TZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p05ex9yv8lokd8n19piw7ho2aew1.htm), [`E8601LZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1n1herszkm4zjn14rolyzfaagf8.htm), [`B8601LZ`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n164ieciusyt4pn0z3wxpxpah46f.htm) | ISO time with a UTC offset |
| [`TOD`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p06erle1ezuickn0zv2omg9xzxkh.htm), [`TIMEAMPM`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0xb6ahaca5eykn1crzpqu3u30i4.htm), [`E8601TX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1ezwwcbszzbc9n1bsclfuxqmhih.htm), [`B8601TX`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1mp0jkdvfo34ln18vgiteo1arpt.htm) | takes a time or a datetime: **no kind** |

## Numeric formats: kind number

None of these makes a column an integer.

| Format | What it does to the shown value |
|---|---|
| [`w.d`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1n7bmvs1brl23n1dj9cbzau39df.htm) | rounds to fit. With no `d` no decimal point is shown, so 1.5 is shown as a whole number |
| [`BEST`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1fum54c93f8r0n1wrs5mrb05nzi.htm) | SAS picks the notation, maybe scientific. **Kind none**: it is the default |
| [`BESTD`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0wi1eyjui7p3fn1g7912tl3lqyg.htm) | lines up decimals, prints integers without them |
| [`COMMA`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0sad1pg4gsni3n1gbjue9fxzyhq.htm) (`COMMAX` swaps comma and point) | 23451.23 shown as `23,451.23` |
| [`DOLLAR`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p03sgbuduqemljn1nqj7qm1leql9.htm) (`DOLLARX` swaps) | 1254.71 shown as `$1,254.71` |
| [`Z`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p09lpr3kmbh8fen1qepuv6zc1ldd.htm) | leading zeros, `z8.` shows 1350 as `00001350`. Often a code, but the stored value is a number |
| [`PERCENT`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p0c7jsl3orer8fn14dll459ifzmm.htm) | **multiplies by 100**: 0.1 shown as `10%`, negatives in brackets |
| [`PERCENTN`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1dnjiagqol30jn18ln19co8meo9.htm) | the same with a minus sign |
| `NEGPAREN`, `NUMX`, `E`, `FRACT`, `PVALUE`, `ROMAN`, `WORDS`, `WORDF`, `SSN`, `D`, and the binary, packed, zoned and hex families ([list](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0p2fmevfgj470n17h4k9f27qjag.htm)) | other ways to write a number |

A format with too little room [may fall back to `BEST` or print asterisks](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n134ahpcz8murvn1x7went6p2czo.htm).

## Character formats: kind text

| Format | What it does to the shown value |
|---|---|
| [`$w.`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n02aiion6v9r6an12db5exllrow3.htm), [`$CHARw.`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n1oily9h2mwp5cn1dtb5qu8tcj7u.htm) | writes the text, cut to the width |
| [`$UPCASE`](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/p1se7ztu8c931xn1cyh32znqjkkf.htm) | shows it in capitals, the stored text does not change |
| `$QUOTE`, `$REVERS`, `$REVERJ`, `$MSGCASE`, `$HEX`, `$OCTAL`, `$BINARY`, `$ASCII`, `$EBCDIC`, `$BASE64X`, `$VARYING` ([list](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0p2fmevfgj470n17h4k9f27qjag.htm)) | another writing of the text |
| `$N8601B`, `$N8601BA`, `$N8601E`, `$N8601EA`, `$N8601EH`, `$N8601EX`, `$N8601H`, `$N8601X` ([list](https://support.sas.com/documentation/cdl/en/leforinforref/64790/HTML/default/n0p2fmevfgj470n17h4k9f27qjag.htm)) | ISO durations, datetimes and intervals held in a **character** column. Kind text: the column is `CHAR` |

## Carrying length, format and label: DATA step

A column's [default format is `BEST12.` for numbers and `$w.` for text, and a new variable gets its type and length where it first appears](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001103996.htm).

| Case | Length | Format and label | Source |
|---|---|---|---|
| `data b; set a;` | from `a` | from `a`. This follows from the rule in the next row; no page says it of one input | [combining data sets](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001107839.htm) |
| `SET`, `MERGE`, `UPDATE`, same column in several inputs | from the **first** data set that has the column | from the first data set that has the column **with that attribute**. An explicit statement wins | [combining data sets](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001107839.htm) |
| Same column, different type | the step stops with an error | | [same](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001107839.htm) |
| `LENGTH` or `ATTRIB LENGTH=` | wins only when **before** `SET`, `MERGE` or `UPDATE` | | [combining](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001107839.htm), [`ATTRIB`](https://support.sas.com/documentation/cdl/en/lestmtsref/63323/HTML/default/n1wxb7p9jkxycin16lz2db7idbnt.htm) |
| `FORMAT` or `ATTRIB FORMAT=` | | set and kept in the output | [`FORMAT`](https://support.sas.com/documentation/cdl/en/lestmtsref/63323/HTML/default/n0d5oq7e0oia0wn13nsins0x8nmh.htm) |
| `format x;` with no format name | | **removes** the format. Place it after `SET` | [`FORMAT`](https://support.sas.com/documentation/cdl/en/lestmtsref/63323/HTML/default/n0d5oq7e0oia0wn13nsins0x8nmh.htm) |
| `label x=' ';` | | **removes** the label | [`LABEL`](https://support.sas.com/documentation/cdl/en/lestmtsref/63323/HTML/default/n1r8ub0jx34xfsn1ppcjfe0u16pc.htm) |
| `y = x;` (new column) | that of the expression | type and length are all the pages state: no format or label is said to follow | [ways to create variables](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a000695113.htm) |
| `length` on a numeric column | changes the stored size in the output only, not the value's type | | [attributes](https://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a001103996.htm) |

## Carrying length, format and label: PROC SQL

| Case | What is carried | Source |
|---|---|---|
| `create table ... as select` a plain column | type, length, informat and format of the source column. The label follows too in the SAS example: the text does not say so, but its log shows a label on a column that the query did not label | [creating tables](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/p1l9ypkml4febvn0zsbkwev7v5x9.htm) |
| `select Area as SquareMiles` | renamed, keeps format and informat. The log in the SAS example shows `label='SquareMiles'` too | [same, `DENSITIES` example](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/p1l9ypkml4febvn0zsbkwev7v5x9.htm) |
| Expression | only what the query states. In the example `Population/Area format=6.2 as Density` has that format and no label | [same](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/p1l9ypkml4febvn0zsbkwev7v5x9.htm) |
| `format=`, `label=`, `length=`, `informat=` after a column | set for good in `CREATE TABLE`, `CREATE VIEW`, `ALTER` | [column-modifier](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/n09x2o5dobk74an1mupf5f3y8emt.htm) |
| `create table t like s` | same columns and attributes, no rows | [creating tables](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/p1l9ypkml4febvn0zsbkwev7v5x9.htm) |
| Set operators | columns match by position (by name with `CORR`). Names come from the first query, or from the second where the first gives none. Types must match | [set operators](https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/n0vo2lglyrnexwn14emi8m0jqvrj.htm), [query-expression](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002473694.htm) |
| `UNION` length, format, label; `CASE` result | not stated in the pages read: see Open | |

## Carrying length, format and label: PROC SORT and APPEND

| Case | What happens | Source |
|---|---|---|
| `proc append`, column in both | `BASE=` attributes prevail. A different `DATA=` format is ignored and the values are **not converted**, with a warning | [`APPEND`](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/n19kwc3onglzh2n1l2k4e39edv3x.htm) |
| Longer in `DATA=`, or other type | needs `FORCE`. `BASE=` length and type win: text is cut, a wrong type becomes missing | [same](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/n19kwc3onglzh2n1l2k4e39edv3x.htm) |
| Constraints | copied (not referential ones) only when `BASE=` does not exist. Otherwise only rows are added | [same](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/n19kwc3onglzh2n1l2k4e39edv3x.htm) |
| `proc sort` in place | keeps integrity constraints and indexes | [`SORT` constraints](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/n0dfgtljqhw7vdn1rq5o8ehuh12t.htm) |
| `proc sort out=new` | **keeps no constraints or indexes** | [same](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/n0dfgtljqhw7vdn1rq5o8ehuh12t.htm) |
| `FORMAT` or `ATTRIB` in any procedure that writes a data set | the format stays on the output | [associating formats](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/p0owakbeh7u19cn0zrqftqldevpq.htm) |

## `not null` and primary keys

A SAS `NOT NULL` excludes [every missing value, special missing values included](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002294522.htm), and a primary key is unique and never missing.

```sas
proc sql;
  create table t (
    id num not null,                       /* column constraint  */
    code char(2) primary key);             /* column constraint  */
  create table u (
    a num, b num, c num,
    constraint pk primary key(a, b),       /* named, table level */
    constraint nn not null(c));
  alter table v add constraint pk primary key(a, b);
quit;

proc datasets library=work;
  modify w;
    ic create nn = not null(c);
    ic create pk = primary key(a b);
quit;
```

| Form | Notes | Source |
|---|---|---|
| Column constraint after the column: `NOT NULL`, `PRIMARY KEY`, `UNIQUE` or `DISTINCT`, `CHECK`, `REFERENCES` | SAS names it itself (`_NM0001_`, `_PK0001_`) | [`CREATE TABLE`](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002294522.htm) |
| Table level: `constraint name primary key(a, b)`, or the same without `constraint name` | column order is the key order | [same](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002294522.htm) |
| `ALTER TABLE ... ADD`, `DROP CONSTRAINT`, `DROP PRIMARY KEY` | adds or removes later | [`ALTER TABLE`](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002473671.htm) |
| `IC CREATE <name=> constraint <MESSAGE='..'>` inside a `MODIFY` run group | `NOT NULL (variable)`, `PRIMARY KEY (variables)` | [`IC CREATE`](https://support.sas.com/documentation/cdl/en/proc/65145/HTML/default/p16uvvbluwnpwun1n74x9odgg9r9.htm) |

## What other lineage tools show

| Tool | Types and meaning | Impact | Source |
|---|---|---|---|
| OpenLineage | schema field has `name`, `type`, `description`, nested `fields`. Column lineage says `DIRECT` (`IDENTITY`, `TRANSFORMATION`, `AGGREGATION`) or `INDIRECT` (`JOIN`, `GROUP_BY`, `FILTER`, `SORT`, `WINDOW`, `CONDITIONAL`), with a description and a masking flag | a standard, no view | [schema](https://openlineage.io/docs/spec/facets/dataset-facets/schema), [column lineage](https://openlineage.io/docs/spec/facets/dataset-facets/column_lineage_facet) |
| dbt | column is marked passthrough, rename or transformed, with the formula. Passthrough and renamed columns inherit the upstream description and show where it came from. `select` only: joins and filters are not shown. `not_null` and `primary_key` are declared constraints, and whether they are enforced depends on the warehouse | exposures name the dashboards and apps that use a model, with an owner | [column lineage](https://docs.getdbt.com/docs/explore/column-level-lineage), [constraints](https://docs.getdbt.com/reference/resource-properties/constraints), [exposures](https://docs.getdbt.com/docs/build/exposures) |
| DataHub | descriptions and glossary terms pass to downstream columns, marked with an icon that shows the origin and the hops between | dependencies by number of hops, filters, CSV export | [docs propagation](https://docs.datahub.com/docs/automations/docs-propagation), [term propagation](https://docs.datahub.com/docs/automations/glossary-term-propagation), [impact analysis](https://docs.datahub.com/docs/act-on-metadata/impact-analysis) |
| OpenMetadata | description, owners, tier, tags, glossary terms beside each affected asset | a table: asset level or column level, **Node Depth** (hops), filters, CSV export | [explore](https://docs.open-metadata.org/latest/how-to-guides/data-lineage/explore) |
| Collibra | technical lineage: columns with source code and transformation detail. Business summary lineage: column to column only, for analysts | named as a use of the product | [about](https://docs.collibra.com/platform/platform-products-and-features/data-lineage/data-lineage-basics/about-collibra-data-lineage) |
| IBM Manta | column level, "indirect data dependencies", historical versions | named, not described | [product page](https://www.ibm.com/products/manta-data-lineage) |
| IBM's SAS import | reads SAS files only. Both branches of `%if` are read and must be corrected by hand. Table definitions for outside libraries must be supplied | | [SAS lineage](https://www.ibm.com/docs/en/DSXDOC/wsj/lineage/lineage-sas.html) |
| SAS DI Studio | | impact and reverse impact: the tables, columns, jobs and transformations affected by, or feeding, a table or column; tree or diagram | [impact analysis](https://support.sas.com/documentation/cdl/en/etlug/69395/HTML/default/p13kmxhmyi0o0hn1urr3q07nu0t1.htm) |
| SAS Lineage (Viya) | the columns of an analysed table, by name or label; search by column data type, semantic type and privacy | "a business-level impact analysis view" | [user's guide](https://documentation.sas.com/api/collections/dprepcdc/v_023/docsets/dmlinug/content/dmlinug.pdf?locale=en) |

### Worth copying

- **Keep how a value moved** apart from where from: passthrough, rename, transformed (dbt), and direct or indirect (OpenLineage). The direct and indirect names are a standard we already emit into.
- **Inherit a label only through a plain copy, and say where it came from** (dbt, DataHub). This matches the rule in #209 for kinds.
- **Impact as a flat table** with hops, asset or column level, and an export (OpenMetadata, DataHub). #209 asks for the same.
- **Reverse impact** beside impact, in the same words (SAS DI Studio), which users of SAS already know.
- Not worth copying: tiers, owners and tags. They are filled in by hand, which #212 dropped.

## Open

| Not settled | What would settle it |
|---|---|
| Format and label of a `UNION` or `OUTER UNION` result when the two sides differ, and its length | run it on SAS and read `PROC CONTENTS` |
| Format, label and length of a `CASE` result, a function result and `coalesce` | the same |
| Whether `y = x;` leaves `y` without the format and label of `x` (the pages give only type and length) | the same |
| Whether `proc sort out=` keeps length, format and label. No page read says it; #209's "plain copy" assumes it | `proc contents` on both tables |
| Why the SAS example shows `label='SquareMiles'` on an alias: whether an alias of a labelled column keeps the old label | a column with a label, renamed with `as`, then `describe table` |
| Attributes a new `BASE=` table gets when `APPEND` creates it | the `APPEND` log and `PROC CONTENTS` |
| `E8601TX.` and `B8601TX.`: the page speaks of time values and of datetime values | run both on a time and on a datetime |
| National language formats (`NLDATE` and the like) and informats: not surveyed | the National Language Support reference |
| Whether 9.4 editions of the statement, SQL and procedure books differ from the 9.3 and 9.2 ones read here | read the 9.4 pages on documentation.sas.com |
| What data types and business terms Collibra and IBM Manta show in their lineage views. IBM's viewer guide is behind a login | the vendors' user guides or a demo |
| Whether SAS Lineage on Viya shows column to column lineage: the guide read describes none | a current guide, or a demo |
