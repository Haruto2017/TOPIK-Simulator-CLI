"use strict";

// Draw on an integer grid. No web fonts, sprite downloads or quiz answers.
function vocabArt(id, original = false) {
  const descriptions = {
    cafe: "A latte and cookies by a café window",
    returns: "Shirts hanging on a clothing rack",
    hotel: "A reception desk, luggage and a brass bell",
    lost: "A missing phone with a map pin",
    office: "A meeting presentation and a clock",
    delivery: "A delivery scooter carrying a parcel",
    airport: "A passenger airplane taxiing past the terminal",
    salon: "A salon chair and lit mirror beside a trolley",
    metro: "A train arriving at an elevated platform in Seoul",
    menu: "Steaming soup with rice and side dishes",
    numbers: "A wooden abacus on a sunny desk",
    counters: "Crates of fruit at a market stall",
    colors: "Open paint jars and a brush in a studio",
  };
  const canvas = document.createElement("canvas");
  canvas.dataset.scene = id;
  canvas.width = 180;
  canvas.height = 54;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", descriptions[id] || "Study illustration");
  Object.assign(canvas.style, { display: "block", width: "100%", height: "auto", imageRendering: "pixelated" });
  const ctx = canvas.getContext?.("2d");
  if (!ctx) return canvas;

  const ink = "#293955", blue = "#427abd", sky = "#acd9ef", snow = "#fff9e3";
  const jade = "#428e79", mint = "#91c78d", gold = "#ffc561", peach = "#ec9358";
  const wood = "#bd805b", bark = "#865454", shade = "#cf936c", tin = "#98b2c7";
  const rect = (x, y, w, h, color) => {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  };
  const oval = (x, y, rx, ry, color) => {
    for (let row = -ry; row <= ry; row++) {
      const dx = Math.floor(rx * Math.sqrt(1 - (row / (ry + 0.4)) ** 2));
      rect(x - dx, y + row, dx * 2 + 1, 1, color);
    }
  };
  const sparkle = (x, y) => {
    rect(x - 2, y, 5, 1, snow);
    rect(x, y - 2, 1, 5, snow);
  };
  function city() {
    rect(0, 0, 180, 54, sky);
    oval(149, 12, 8, 8, snow);
    for (const [x, y] of [[14, 7], [59, 13], [93, 6], [169, 14]]) {
      oval(x, y, 6, 3, snow);
      oval(x + 4, y + 2, 13, 1, snow);
    }
    oval(113, 31, 35, 10, "#7dabc1");
    rect(116, 4, 1, 19, ink);
    rect(115, 12, 3, 10, tin);
    rect(112, 10, 9, 3, ink);
    rect(113, 10, 7, 1, snow);
    for (let x = 0; x < 180; x += 9) {
      const y = 17 + x % 13;
      rect(x, y, 8, 18, "#7894b3");
      for (let i = 1; i < 8; i += 3) rect(x + i, y + 2, 1, 3, sky);
    }
  }
  function table() {
    rect(0, 28, 180, 26, "#efbd8f");
    for (let y = 31; y < 54; y += 7) {
      rect(0, y, 180, 1, "#deaa7f");
      for (let x = y % 19; x < 180; x += 37) rect(x, y + 2, 14, 1, "#ffcf97");
    }
  }
  function airport() {
    rect(0, 30, 180, 24, tin);
    rect(0, 42, 180, 12, "#7585a1");
    for (let x = 0; x < 180; x += 28) rect(x, 47, 17, 2, snow);
    rect(15, 10, 7, 23, "#e6eff0");
    rect(10, 9, 17, 5, ink);
    rect(11, 9, 15, 3, jade);
    rect(18, 2, 1, 6, ink);
    rect(9, 7, 19, 2, snow);
    oval(102, 40, 61, 2, "#7c91ab");
    for (const x of [78, 137]) {
      rect(x, 32, 2, 6, ink);
      oval(x + 1, 38, 2, 2, ink);
    }
    for (let i = 0; i < 10; i++) {
      rect(35 + i, 4 + i * 2, 8 + i, 2, blue);
      rect(81 + i * 2, 11 + i, 9 + i, 1, tin);
    }
    rect(47, 20, 98, 15, snow);
    oval(144, 28, 14, 7, snow);
    oval(48, 26, 11, 6, snow);
    rect(144, 24, 9, 3, ink);
    rect(44, 29, 109, 2, blue);
    for (let x = 57; x < 138; x += 5) rect(x, 24, 3, 2, ink);
    for (let i = 0; i < 12; i++) rect(94 - i * 2, 30 + i, 22 - i, 1, tin);
    oval(103, 36, 10, 4, blue);
    oval(111, 36, 3, 4, ink);
    rect(98, 34, 8, 1, sky);
  }
  function salon() {
    rect(0, 0, 180, 54, "#f5d5ab");
    rect(0, 36, 180, 18, "#e3b494");
    rect(0, 35, 180, 2, wood);
    rect(50, 2, 70, 32, bark);
    rect(55, 4, 60, 27, tin);
    for (let i = 0; i < 25; i++) {
      rect(57 + i, 29 - i, 8, 1, sky);
      rect(70 + i, 29 - i, 2, 1, sky);
    }
    for (const x of [52, 117]) {
      for (let y = 6; y < 31; y += 6) oval(x, y, 1, 1, snow);
    }
    rect(32, 31, 106, 3, wood);
    for (const x of [38, 45, 124, 131]) {
      rect(x + 1, 20, 2, 4, ink);
      rect(x, 23, 5, 8, x % 2 ? peach : jade);
      rect(x + 1, 25, 3, 3, snow);
    }
    oval(85, 49, 20, 3, shade);
    rect(83, 37, 4, 11, ink);
    rect(72, 47, 26, 2, ink);
    rect(62, 28, 46, 11, ink);
    rect(66, 18, 38, 20, ink);
    rect(68, 20, 34, 17, jade);
    rect(69, 20, 32, 1, mint);
    for (const x of [148, 164]) oval(x, 46, 2, 2, ink);
    rect(144, 25, 25, 20, ink);
    for (let y = 27; y < 45; y += 6) {
      rect(146, y, 21, 4, blue);
      rect(154, y, 5, 1, sky);
    }
    rect(154, 17, 3, 8, ink);
    rect(149, 12, 11, 8, peach);
    rect(159, 14, 7, 4, ink);
    sparkle(102, 11);
  }
  function train() {
    rect(0, 37, 180, 17, ink);
    rect(0, 16, 133, 22, ink);
    rect(0, 14, 126, 2, tin);
    rect(0, 17, 126, 19, "#e6eff0");
    rect(0, 30, 126, 4, jade);
    for (let x = 2; x <= 104; x += 17) {
      const door = x % 34 === 19;
      if (door) rect(x, 18, 14, 18, tin);
      rect(x + 1, 20, 12, 8, ink);
      rect(x + 2, 21, 10, 4, blue);
      rect(x + 3, 21, 2, 3, sky);
      rect(x + 6, 19, 1, door ? 17 : 10, door ? snow : tin);
    }
    rect(124, 18, 11, 19, ink);
    rect(125, 19, 8, 9, blue);
    rect(126, 19, 3, 6, sky);
    rect(130, 32, 4, 2, gold);
    rect(0, 41, 180, 13, tin);
    rect(0, 41, 180, 3, gold);
    for (let x = 0; x < 180; x += 6) rect(x, 42, 3, 1, peach);
    for (let x = 0; x < 180; x += 22) rect(x, 45, 1, 9, "#8196af");
    for (const x of [23, 155]) {
      rect(x, 0, 5, 47, ink);
      rect(x, 0, 2, 46, blue);
      rect(x - 3, 45, 11, 3, ink);
    }
    rect(0, 0, 180, 3, ink);
    rect(0, 3, 180, 1, blue);
  }
  function soup() {
    rect(0, 0, 180, 28, "#879db0");
    for (let x = 1; x < 180; x += 15) rect(x, 0, 14, 28, "#99b2c0");
    table();
    for (const [x, y, fill] of [[39, 27, snow], [30, 42, peach], [139, 24, jade], [150, 38, gold]]) {
      oval(x + 2, y + 5, 15, 3, shade);
      oval(x, y + 2, 14, 6, tin);
      oval(x, y, 14, 5, snow);
      oval(x, y - 1, 11, 4, fill);
      for (let i = -7; i < 9; i += 5) rect(x + i, y - 2 + i % 2, 3, 2, fill === snow ? "#eee3c7" : "#ffdc91");
    }
    oval(92, 46, 32, 5, shade);
    oval(89, 32, 30, 16, ink);
    oval(89, 29, 31, 12, "#455a71");
    oval(89, 28, 29, 11, ink);
    oval(89, 28, 27, 9, snow);
    for (const [x, y] of [[77, 28], [91, 25], [94, 31], [83, 32], [102, 27]]) {
      rect(x, y, 7, 3, "#e6bf92");
      rect(x - 3, y - 1, 4, 2, jade);
      rect(x - 2, y, 2, 1, mint);
    }
    for (const x of [78, 87, 96]) {
      const y = 14 + x % 5;
      for (let i = 0; i < 5; i++) rect(x + [0, 2, 2, 0, -1][i], y - i * 3, 3, 3, "#e4eef0");
    }
    for (const x of [122, 126]) rect(x, 19, 2, 31, bark);
  }
  function abacus() {
    oval(92, 46, 56, 5, shade);
    rect(37, 5, 106, 41, bark);
    rect(38, 5, 104, 39, wood);
    rect(42, 9, 96, 31, snow);
    for (let y = 14; y <= 36; y += 10) {
      rect(42, y, 96, 2, tin);
      for (let i = 0; i < 10; i++) {
        const x = 47 + i * 8 + (i >= (y === 14 ? 6 : y === 24 ? 3 : 8) ? 14 : 0);
        oval(x, y, 3, 4, i < 5 ? blue : peach);
        rect(x - 1, y - 2, 2, 2, i < 5 ? sky : gold);
      }
    }
    sparkle(24, 18);
    sparkle(159, 11);
  }
  function market() {
    for (let x = 0; x < 180; x += 12) {
      const fabric = x % 24 ? snow : jade;
      rect(x, 0, 12, 6, fabric);
      oval(x + 5, 6, 6, 4, fabric);
    }
    for (const [x, fruit, light] of [[35, peach, gold], [90, mint, snow], [145, gold, snow]]) {
      oval(x, 48, 25, 3, shade);
      rect(x - 23, 26, 46, 16, bark);
      for (let row = 0; row < 2; row++) {
        for (let i = 0; i < 3 + row; i++) {
          const a = x + (i - 1) * 12 - row * 6, b = 23 + row * 9;
          oval(a, b, 6, 6, fruit);
          rect(a - 3, b - 3, 2, 2, light);
          rect(a, b - 7, 2, 3, bark);
          rect(a + 2, b - 7, 4, 2, jade);
        }
      }
      rect(x - 23, 35, 46, 13, wood);
      for (let y = 35; y < 48; y += 6) rect(x - 23, y, 46, 1, bark);
      rect(x - 21, 35, 3, 12, "#ffcf97");
      rect(x + 18, 35, 3, 12, "#ffcf97");
    }
  }
  function paints() {
    for (const [x, y, paint] of [[26, 26, jade], [58, 16, peach], [90, 25, gold], [122, 17, blue], [154, 26, "#9972bf"]]) {
      oval(x, y + 18, 16, 4, shade);
      oval(x, y + 15, 13, 4, ink);
      rect(x - 13, y, 27, 15, ink);
      rect(x - 12, y, 25, 15, paint);
      rect(x - 9, y + 6, 3, 8, snow);
      oval(x, y, 14, 5, snow);
      oval(x, y, 12, 4, ink);
      oval(x, y + 1, 11, 3, paint);
    }
    for (let i = 0; i < 19; i++) rect(90 + i, 24 - i, 3, 3, i > 15 ? ink : wood);
    sparkle(77, 10);
  }
  function windowDesk() {
    city();
    for (const x of [0, 44, 132, 176]) rect(x,0,4,29,ink);
    rect(0,27,180,2,ink);
    table();
  }
  function plant(x, y) {
    oval(x,y+1,11,2,shade);
    rect(x-1,y-21,2,15,jade);
    for (const d of [-1,1]) {
      oval(x+d*5,y-12,5,3,jade);
      oval(x+d*3,y-18,4,4,mint);
      rect(x+d*4,y-20,2,2,snow);
    }
    rect(x-6,y-8,12,9,bark);
    rect(x-7,y-9,14,3,peach);
    rect(x-5,y-6,4,6,wood);
  }
  function latte() {
    windowDesk();
    plant(21,39);
    oval(85,46,34,5,shade);
    oval(85,43,33,5,snow);
    oval(105,30,10,8,ink);
    oval(105,30,8,6,snow);
    oval(106,30,5,4,wood);
    oval(84,35,20,9,tin);
    rect(64,23,41,13,tin);
    rect(66,24,34,14,snow);
    oval(84,23,20,7,snow);
    oval(84,23,17,5,bark);
    oval(84,23,15,4,wood);
    for (const x of [79,89]) oval(x,22,5,2,snow);
    for (let i=0;i<4;i++) rect(77+i*2,23+i,15-i*4,1,snow);
    for (const x of [78,87]) for (let i=0;i<3;i++) rect(x+i%2*2,4+i*4,2,4,snow);
    oval(146,40,20,4,snow);
    for (const x of [139,151,145]) {
      const y=x===145?31:36;
      oval(x,y,9,4,bark);
      oval(x,y-2,9,4,gold);
      for (const n of [-5,0,5]) rect(x+n,y-3+n%2,2,2,bark);
    }
  }
  function wardrobe() {
    rect(0,0,180,54,"#f4dbbe");
    rect(0,43,180,11,wood);
    for (const x of [11,168]) rect(x,3,3,46,ink);
    rect(11,5,160,2,ink);
    for (const [x,c] of [[34,jade],[71,peach],[108,blue],[145,snow]]) {
      rect(x-1,4,2,10,bark);
      rect(x,3,4,2,bark);
      for(let i=0;i<6;i++) rect(x-i*2,11+i,4*i+1,1,bark);
      rect(x-14,16,29,10,ink);
      rect(x-10,19,21,22,ink);
      rect(x-13,16,27,9,c);
      rect(x-9,20,19,20,c);
      rect(x-4,16,9,3,ink);
      rect(x-3,16,7,2,"#f4dbbe");
      rect(x-8,38,16,1,shade);
      rect(x+3,22,5,5,tin);
      rect(x+3,22,5,1,ink);
    }
  }
  function hotel() {
    rect(0,0,180,54,"#596888");
    for (let x=3;x<180;x+=9) rect(x,0,2,32,"#515c7c");
    rect(79,0,22,32,bark);
    for(const x of [80,91]) rect(x,0,9,32,wood);
    rect(61,6,6,10,ink);
    rect(63,8,2,3,gold);
    for (const x of [29,150]) {
      rect(x,0,1,10,ink);
      oval(x,11,5,4,gold);
      rect(x-6,12,13,2,snow);
    }
    rect(0,31,180,23,wood);
    rect(0,32,180,4,gold);
    for(let x=1;x<180;x+=6) rect(x,36,2,18,bark);
    rect(32,17,28,14,ink);
    rect(34,19,24,9,tin);
    rect(43,22,5,4,snow);
    oval(91,30,12,2,ink);
    rect(89,18,4,4,snow);
    oval(91,26,8,5,gold);
    rect(83,26,17,4,gold);
    rect(86,23,3,3,snow);
    plant(135,29);
    for(const x of [149,166]) rect(x,20,2,12,ink);
    rect(149,19,19,3,ink);
    rect(143,28,31,23,ink);
    rect(144,29,29,20,jade);
    for(let x=147;x<173;x+=6) rect(x,30,2,18,mint);
    rect(153,27,7,8,snow);
  }
  function phone() {
    table();
    oval(90,45,31,4,shade);
    rect(74,3,32,44,ink);
    rect(76,7,28,35,blue);
    rect(86,4,8,1,tin);
    oval(90,44,1,1,snow);
    oval(90,19,8,8,peach);
    oval(90,19,3,3,snow);
    for(let i=0;i<7;i++) rect(84+i,24+i,13-i*2,1,peach);
    rect(81,35,18,2,sky);
    for(const x of [52,128]) {
      oval(x,23,9,9,snow);
      rect(x-4,17,8,3,ink); rect(x+2,20,3,3,ink);
      rect(x-1,22,5,2,ink); rect(x-1,24,2,2,ink); rect(x-1,28,2,2,ink);
    }
    sparkle(34,16); sparkle(142,32);
  }
  function office() {
    windowDesk();
    plant(22,42);
    rect(81,29,13,10,ink); rect(73,37,29,3,ink);
    rect(53,4,70,30,ink); rect(55,6,66,25,snow);
    rect(55,6,66,4,blue);
    for(let i=0;i<4;i++){
      rect(60,13+i*4,16+i%2*7,2,tin);
      rect(88+i*7,24-i*4,5,5+i*4,[jade,peach,blue,gold][i]);
    }
    rect(60,42,55,7,ink);
    for(let x=62;x<114;x+=4) for(const y of [43,46]) rect(x,y,3,2,tin);
    oval(147,19,13,13,ink); oval(147,19,11,11,snow);
    rect(146,11,2,10,ink); rect(147,19,8,2,peach);
    oval(128,44,5,6,tin); rect(128,39,1,3,ink);
  }
  function delivery() {
    rect(0,29,180,25,"#7187a1");
    for(let i=0;i<180;i+=27) rect(i,46,15,2,snow);
    oval(93,41,47,3,ink);
    for(const x of [63,121]){
      oval(x,36,8,8,ink); oval(x,36,5,5,tin); oval(x,36,2,2,snow);
    }
    rect(53,12,36,20,bark); rect(54,13,34,17,gold);
    rect(68,13,6,17,wood); rect(56,17,9,6,snow);
    rect(78,25,20,5,ink); rect(80,29,18,8,peach); rect(93,35,21,4,peach);
    for(let i=0;i<11;i++) rect(108+i,32-i*2,8,3,peach);
    rect(109,11,15,3,ink); rect(122,12,6,5,gold);
    for(let i=0;i<5;i++) rect(52+i*3,28-i,25,2,peach);
    for(const x of [15,30,135,154]) rect(x,34+x%7,13,1,sky);
  }
  if (id === "cafe") latte();
  else if (id === "returns") wardrobe();
  else if (id === "hotel") hotel();
  else if (id === "office") office();
  else if (id === "menu") soup();
  else if (id === "salon") salon();
  else {
    city();
    if (id === "delivery") delivery();
    else if (id === "lost") phone();
    else if (id === "metro") train();
    else if (id === "airport") airport();
    else {
      table();
      if (id === "numbers") abacus();
      if (id === "counters") market();
      if (id === "colors") paints();
    }
  }
  if (!original) applyPixelEdits(canvas, id);
  return canvas;
}
