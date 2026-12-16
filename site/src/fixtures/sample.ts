/**
 * SAMPLE DATA for the component gallery. Match id, teams, sides, winner,
 * duration and first guardian follow the brief; every player handle and stat
 * below is made up for layout review and must not be read as real results.
 */
import type {
  HeroRef,
  MatchDetail,
  ObjectiveEvent,
  PlayerMatchLine,
  PlayerSummary,
  Side,
  SoulLeadPoint,
  TeamRef,
} from './types';

export const SAMPLE_NOTICE = 'Sample data: player names and statistics are invented for design review.';

export const teams = {
  auskr: { id: 'auskr', name: 'AUSKR', tag: 'AUS' },
  focus: { id: 'team-focus', name: 'Team Focus', tag: 'FCS' },
  nocturne: { id: 'nocturne', name: 'Nocturne', tag: 'NOC' },
} as const satisfies Record<string, TeamRef>;

const hero = (id: number, name: string): HeroRef => ({ id, name, portrait: null });

export const heroes = {
  infernus: hero(1, 'Infernus'),
  seven: hero(2, 'Seven'),
  vindicta: hero(3, 'Vindicta'),
  ladyGeist: hero(4, 'Lady Geist'),
  abrams: hero(6, 'Abrams'),
  wraith: hero(7, 'Wraith'),
  mcginnis: hero(8, 'McGinnis'),
  paradox: hero(10, 'Paradox'),
  dynamo: hero(11, 'Dynamo'),
  kelvin: hero(12, 'Kelvin'),
  haze: hero(13, 'Haze'),
  bebop: hero(15, 'Bebop'),
  greyTalon: hero(17, 'Grey Talon'),
  moKrill: hero(18, 'Mo & Krill'),
  shiv: hero(19, 'Shiv'),
  ivy: hero(20, 'Ivy'),
  warden: hero(25, 'Warden'),
  yamato: hero(27, 'Yamato'),
  lash: hero(31, 'Lash'),
  viscous: hero(35, 'Viscous'),
  pocket: hero(50, 'Pocket'),
  mirage: hero(52, 'Mirage'),
} as const satisfies Record<string, HeroRef>;

const DURATION_S = 43 * 60 + 11;
const minutes = DURATION_S / 60;

function line(
  accountId: number,
  handle: string,
  side: Side,
  h: HeroRef,
  k: number,
  d: number,
  a: number,
  souls: number,
  damage: number,
  healing: number,
  lastHits: number,
  denies: number,
  level: number,
): PlayerMatchLine {
  return {
    player: { accountId, handle },
    hero: h,
    side,
    kills: k,
    deaths: d,
    assists: a,
    souls,
    soulsPerMin: Math.round((souls / minutes) * 10) / 10,
    damage,
    healing,
    lastHits,
    denies,
    level,
  };
}

export const players: PlayerMatchLine[] = [
  // Amber: AUSKR
  line(110001, 'Kestrel', 'amber', heroes.haze, 9, 6, 11, 47210, 61840, 2210, 412, 31, 32),
  line(110002, 'Marrow', 'amber', heroes.abrams, 4, 8, 16, 38460, 39120, 11870, 301, 22, 30),
  line(110003, 'Lumen', 'amber', heroes.dynamo, 2, 7, 21, 33190, 24760, 18420, 244, 17, 29),
  line(110004, 'Thistle', 'amber', heroes.infernus, 7, 7, 12, 43880, 55310, 3140, 389, 28, 31),
  line(110005, 'Okapi', 'amber', heroes.kelvin, 3, 9, 18, 31520, 21980, 24630, 198, 12, 28),
  line(110006, 'Brine', 'amber', heroes.greyTalon, 6, 8, 9, 40970, 50220, 0, 356, 40, 30),
  // Sapphire: Team Focus
  line(220001, 'Vesper', 'sapphire', heroes.seven, 12, 4, 10, 52740, 70310, 1980, 448, 36, 34),
  line(220002, 'Corvid', 'sapphire', heroes.paradox, 6, 5, 19, 41260, 42890, 4120, 318, 25, 31),
  line(220003, 'Quill', 'sapphire', heroes.warden, 5, 6, 14, 42030, 48770, 6630, 340, 19, 31),
  line(220004, 'Sable', 'sapphire', heroes.ivy, 1, 6, 27, 34880, 19640, 21750, 211, 14, 29),
  line(220005, 'Ferro', 'sapphire', heroes.lash, 8, 7, 15, 43390, 51060, 2870, 362, 21, 32),
  line(220006, 'Juniper', 'sapphire', heroes.mcginnis, 13, 3, 8, 49610, 66420, 5400, 431, 44, 33),
];

export const objectives: ObjectiveEvent[] = [
  { t: 442, kind: 'guardian', lane: 'yellow', side: 'amber', label: 'First guardian (yellow)' },
  { t: 538, kind: 'guardian', lane: 'blue', side: 'sapphire', label: 'Guardian (blue)' },
  { t: 611, kind: 'guardian', lane: 'green', side: 'amber', label: 'Guardian (green)' },
  { t: 1046, kind: 'walker', lane: 'yellow', side: 'amber', label: 'Walker (yellow)' },
  { t: 1392, kind: 'walker', lane: 'blue', side: 'sapphire', label: 'Walker (blue)' },
  { t: 1655, kind: 'mid-boss', lane: 'mid', side: 'sapphire', label: 'Mid boss' },
  { t: 1801, kind: 'walker', lane: 'green', side: 'sapphire', label: 'Walker (green)' },
  { t: 2158, kind: 'base-guardian', lane: 'base', side: 'sapphire', label: 'Base guardians' },
  { t: 2402, kind: 'shrine', lane: 'base', side: 'sapphire', label: 'Shrines' },
  { t: DURATION_S, kind: 'patron', lane: 'base', side: 'sapphire', label: 'Patron destroyed' },
];

// Amber builds an early lead off the first guardian, peaks before 20:00,
// loses the mid boss fight and Sapphire closes it out.
const leadKeyframes: [number, number][] = [
  [0, 0], [2, 150], [4, 420], [6, 610], [7, 980], [8, 1830], [10, 2240], [12, 3120],
  [14, 3480], [16, 4210], [18, 5020], [19, 4690], [21, 3310], [23, 2050], [24, 2410],
  [26, 980], [27, -760], [28, -2140], [30, -3020], [32, -2580], [34, -4470], [36, -6130],
  [38, -7210], [40, -9840], [42, -12360], [43.18, -13720],
];

export const soulLead: SoulLeadPoint[] = leadKeyframes.map(([m, lead]) => ({
  t: Math.round(m * 60),
  lead,
}));

export const match: MatchDetail = {
  matchId: 152324662,
  event: 'Night Shift — Sample Event',
  stage: 'Upper bracket semifinal',
  seriesLabel: 'AUSKR 1–2 Team Focus',
  game: 3,
  startTime: '2026-11-21T20:14:00Z',
  durationS: DURATION_S,
  patch: '2026-11-14',
  winner: 'sapphire',
  teams: { amber: teams.auskr, sapphire: teams.focus },
  players,
  objectives,
  soulLead,
};

function summary(
  accountId: number,
  handle: string,
  team: TeamRef | null,
  games: number,
  wins: number,
  kills: number,
  deaths: number,
  assists: number,
  spm: number | null,
  dpm: number | null,
  main: HeroRef,
): PlayerSummary {
  return {
    player: { accountId, handle },
    team,
    games,
    wins,
    kills,
    deaths,
    assists,
    soulsPerMin: spm,
    damagePerMin: dpm,
    mainHero: main,
  };
}

export const playerSummaries: PlayerSummary[] = [
  summary(220001, 'Vesper', teams.focus, 38, 26, 402, 171, 388, 1218.4, 1611.2, heroes.seven),
  summary(220006, 'Juniper', teams.focus, 38, 26, 367, 140, 341, 1164.9, 1520.7, heroes.mcginnis),
  summary(110001, 'Kestrel', teams.auskr, 41, 23, 351, 226, 410, 1131.7, 1488.3, heroes.haze),
  summary(110004, 'Thistle', teams.auskr, 41, 23, 288, 247, 455, 1046.2, 1302.5, heroes.infernus),
  summary(220005, 'Ferro', teams.focus, 36, 25, 279, 219, 498, 1012.8, 1199.9, heroes.lash),
  summary(330001, 'Halcyon', teams.nocturne, 7, 5, 61, 30, 72, 1098.3, 1377.0, heroes.wraith),
  summary(110006, 'Brine', teams.auskr, 41, 23, 232, 290, 377, 972.6, 1203.1, heroes.greyTalon),
  summary(220002, 'Corvid', teams.focus, 38, 26, 214, 198, 640, 961.0, 1004.4, heroes.paradox),
  summary(220003, 'Quill', teams.focus, 37, 25, 197, 230, 512, 983.5, 1141.8, heroes.warden),
  summary(110002, 'Marrow', teams.auskr, 41, 23, 162, 301, 588, 897.2, 912.6, heroes.abrams),
  summary(330002, 'Petrel', teams.nocturne, 4, 1, 18, 29, 31, 902.4, 988.1, heroes.yamato),
  summary(110003, 'Lumen', teams.auskr, 40, 22, 88, 268, 802, 781.9, 588.0, heroes.dynamo),
  summary(220004, 'Sable', teams.focus, 38, 26, 61, 237, 911, 812.4, 471.3, heroes.ivy),
  summary(110005, 'Okapi', teams.auskr, 41, 23, 109, 322, 701, 754.0, 530.6, heroes.kelvin),
  summary(330003, 'Wren', null, 2, 0, 3, 14, 9, null, null, heroes.pocket),
  summary(330004, 'Ashgrove', teams.nocturne, 12, 6, 74, 81, 160, 899.0, 1010.7, heroes.viscous),
  summary(330005, 'Tamsin', teams.nocturne, 12, 6, 52, 77, 213, 846.6, 803.2, heroes.bebop),
  summary(330006, 'Ruck', teams.nocturne, 12, 6, 98, 69, 121, 1003.9, 1260.4, heroes.shiv),
  summary(330007, 'Meridian', teams.nocturne, 12, 6, 37, 88, 244, 801.5, 640.9, heroes.mirage),
  summary(330008, 'Larch', teams.nocturne, 9, 3, 40, 52, 99, 872.0, 905.5, heroes.vindicta),
  summary(330009, 'Oriel', null, 6, 2, 27, 40, 61, 930.2, 1088.4, heroes.ladyGeist),
  summary(330010, 'Fathom', teams.nocturne, 3, 2, 22, 11, 17, 1050.0, 1290.8, heroes.moKrill),
];
