<p align="center">
  <a href="../README.md"><img src="../assets/cenarios_logo.webp" alt="Cenários+" height="44"></a>
</p>

<h1 align="center">Metodologia</h1>

<p align="center">
  O que o painel mostra e como calcula<br>
  <sub><a href="../README.md">Painel de Monitoramento da Tuberculose · Pernambuco</a></sub>
</p>

---

## Sumário

1. [Fonte e cobertura](#1-fonte-e-cobertura)
2. [Os oito indicadores](#2-os-oito-indicadores)
3. [Mapa](#3-mapa)
4. [Abas da direita](#4-abas-da-direita)
5. [Tópicos de interesse](#5-tópicos-de-interesse)
6. [O que fica de fora, e por quê](#6-o-que-fica-de-fora-e-por-quê)

---

Referência para quem lê o painel. Cada número da tela vem de uma das regras
abaixo. Desde dez/2026 a régua é a do **Boletim Epidemiológico de TB do MS**,
a mesma do RecifeTB: as contagens saem do SINAN nacional por município de
residência (`scripts/extrair_indicadores_sinan.py`) e as fórmulas vivem em
`src/data/indicadores.py`. O que a extração antiga trazia, e onde ela
divergia do MS, segue em [`contrato-dados.md`](contrato-dados.md).

## 1. Fonte e cobertura

- **SINAN nacional**, residentes
  em Pernambuco, uma linha por notificação (a primeira de cada
  `sk_sinan_tube`). Só contagens agregadas saem do banco, por ano e
  município: indicadores, casos novos por mês, tópicos e pirâmide. Anos
  2001–2025 no painel; 2026 está na extração, incompleto, e não entra no
  seletor.
- **Casos novos** = tipo de entrada caso novo, não sabe e pós-óbito: a base
  do Boletim. Cards, mapa, ranking, canal, epicurva, pirâmide e tópicos
  contam todos a mesma coisa, e por isso batem entre si: os meses somam o
  ano e cada tópico soma os casos novos do card.
- **Desfecho** só fecha um ano depois: `ANO_MAX_DESFECHO = 2024`. Em 2025 os
  cards de cura, interrupção e encerramento oportuno dizem "Tratamentos de
  2025 ainda em curso", a cura sai do seletor do mapa e os Desfechos mostram
  2024.
- **SIM** para óbitos e mortalidade (`cache_ts_sim_obitos`). O SIM fecha
  depois do SINAN: em 2025 o card de mortalidade fica vazio.
- **População** por município e ano: `pop_total` do `incidence`
  (estimativas do IBGE).
- **Geografia**: 185 municípios (Fernando de Noronha inclusive), 12 regiões
  de saúde e 4 macrorregiões de saúde, das malhas da SES-PE.

## 2. Os oito indicadores

Todos são do **ano selecionado** e do **território selecionado** (o estado,
uma macrorregião, uma região de saúde ou um município). A seta compara com o
ano anterior no mesmo território; a linhazinha mostra os últimos oito anos.
Numa região, cada indicador é recalculado da **soma** das contagens dos
municípios, nunca da média das taxas. Proporção só com 5 ou mais no
denominador.

| Card | Fórmula | PE 2024 |
|---|---|---|
| Incidência /100 mil | casos novos ÷ população × 100.000 | 55,4 (5.285 casos) |
| Mortalidade /100 mil | óbitos do SIM com TB como causa básica ÷ população × 100.000 | 4,97 |
| Cura | curas ÷ casos novos sem falência, mudança de esquema e TB-DR | 56,5% |
| Interrupção | (abandono + abandono primário) ÷ o mesmo denominador | 11,0% |
| Encerrados no prazo | encerrados em até 270 dias do início do tratamento (450 na meningoencefálica e na óssea) ÷ **todos os notificados** | 83,4% |
| Testagem HIV | casos novos com exame (positivo, negativo, em andamento) ÷ casos novos | 80,7% |
| HIV em TARV | em uso de antirretroviral ÷ casos novos com HIV positivo | 50,9% |
| Contatos examinados | contatos examinados ÷ identificados, nos casos novos pulmonares | 80,2% |

Os cards de proporção mostram sob o valor a fração de onde saíram ("2.959 de
5.239"). Antes de dez/2026 o card de PE 2024 dizia 5.246 casos novos (do
`incidence` da extração agregada); a régua do Boletim dá 5.285.

## 3. Mapa

Coroplético por **município**, **região de saúde** ou **macrorregião**
(seletor "Nível do mapa"), sem mapa-base, para incidência, casos,
mortalidade e cura (a cura some no ano em curso). Mapa, ranking e cards
leem a mesma tabela.

Clicar num polígono abre o território, e **tudo** na tela segue. A trilha
acima dos cards (Pernambuco › macro › região › município) leva de volta a
qualquer nível, o município aberto fica contornado no mapa sem perder o
estado de vista, e o endereço da página guarda ano, métrica, recorte e
município: o link abre na mesma tela. Numa região aberta a legenda conta só
os municípios dela. Passar o mouse mostra a linhazinha dos últimos dez anos.

### As três classificações de cor

| Método | Como corta | Para que serve |
|---|---|---|
| **Quebras naturais** | Jenks sobre a série do ano, agrupa parecidos, separa diferentes | ver o desenho do ano |
| **Quintis** | um quinto dos territórios em cada classe | "este município está no quinto superior" |
| **Escala fixa** | cortes declarados no pack, iguais todo ano | comparar dois anos; a única em que a legenda se lê em voz alta |

Cortes da escala fixa (`CORTES_FIXOS` em `src/doencas/tuberculose.py`),
medidos no próprio dado de 2024:

| Métrica | Cortes | Âncora |
|---|---|---|
| Incidência /100 mil | 0 · 20 · 40 · 55 · 110 | 40 = Brasil (40,4); 55 = PE (55,0 na extração antiga, 55,4 no Boletim); 20 e 110 = metade e dobro |
| Mortalidade /100 mil | 0 · 1 · 2,2 · 5 · 10 | 2,2 ≈ Brasil; 5 = PE (4,97); metade e dobro |
| Casos novos | 0 · 5 · 10 · 25 · 50 · 100 | degraus redondos; contagem não tem âncora epidemiológica |
| Cura (%) | 0 · 40 · 60 · 75 · 85 | 85 % = meta do Plano Nacional pelo Fim da TB e da OMS |

A última classe é aberta ("≥ 55") e só ganha o degrau seguinte quando há
território nele: com as 4 macros (máximo 74) a legenda para em "≥ 55"; com
os 185 municípios (máximo 445) aparece "≥ 110, dobro de PE". A legenda traz
o **N** de cada classe.

## 4. Abas da direita

- **Município** (só com município aberto, e abre na frente): a frase com os
  casos e a incidência contra PE; a faixa com a posição entre os 185
  municípios (clicar num ponto troca de município); a teia dos indicadores
  contra PE, cada eixo até o valor que 95% dos municípios não passam; e a
  linha "Como chegou aqui", incidência do município e de PE por ano.
- **Evolução temporal**: canal endêmico (incidência mensal contra a faixa dos
  **cinco** anos anteriores, a decisão está em `src/data/canal.py`) ou
  incidência anual com a meta de 2035 (menos de 10 por 100 mil); embaixo, a
  epicurva com janela de 5, 10 ou 15 anos.
- **Desfechos**: o Sankey "Caminho dos casos novos" (para onde foi cada caso
  novo do ano: cura, interrupção, óbito por TB, óbito por outras causas,
  transferência, sem encerramento), a barra do território contra PE e a
  linha de cura e interrupção por ano com as metas (85% e 5%).
- **Ranking**: os territórios do recorte ordenados pela métrica do mapa, com
  as cores da legenda. Clicar numa barra abre o território.
- **Pirâmide etária**: casos novos por sexo e faixa etária, em contagem ou
  por 100 mil habitantes da faixa (a população por faixa vem de `piramides`).
  Caso com sexo ignorado fica de fora (1 em 5.298 em 2025).

## 5. Tópicos de interesse

Distribuição dos casos novos do recorte em cada variável da ficha: 24
variáveis em cinco grupos, 10 abertas de saída. Saem do banco já agregadas
(`topicos.parquet`), com os rótulos do silver e os acentos devolvidos na
leitura. Abaixo de 5 casos o percentual não é publicado e só a contagem
aparece. Drogas ilícitas e tabagismo voltaram com a fonte nova.

## 6. O que fica de fora, e por quê

- **Mortalidade por município no ano em curso**: o SIM ainda não fechou.
- **Cultura em retratamento**: o Boletim conta em retratamento, e o painel
  só lê casos novos.

---

<p align="center">
  <a href="../README.md"><img src="../assets/cenarios_logo.webp" alt="Cenários+" height="28"></a><br>
  <sub>
    Programa Cenários · Universidade de Brasília ·
    <a href="../README.md">voltar ao README</a>
  </sub>
</p>
