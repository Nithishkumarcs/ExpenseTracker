const SankeyFlow = {
  render(containerId, data, options = {}) {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";

    const alertEl = document.getElementById("sankeyOverspendAlert");
    if (alertEl) {
      if (data.is_over_budget) {
        alertEl.textContent = `⚠ Overspending Alert: Expenses (${Currency.formatShort(data.total_spent)}) exceed Total Budget (${Currency.formatShort(data.total_budget)}) by ${Currency.formatShort(data.overspent_amount)}!`;
        alertEl.classList.remove("hidden");
      } else {
        alertEl.classList.add("hidden");
      }
    }

    const insightEl = document.getElementById("sankeyInsightText");
    if (insightEl) {
      insightEl.textContent = data.insight || "";
    }

    const branches = (data.branches || []).slice(0, options.maxBranches || 8);
    const width = 560;
    const rowHeight = 42;
    const height = Math.max(230, branches.length * rowHeight + 36);

    const svg = d3
      .select(container)
      .append("svg")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("preserveAspectRatio", "xMidYMid meet");

    const defs = svg.append("defs");

    // Rich neon bloom filter
    const glow = defs
      .append("filter")
      .attr("id", "sankeyGlow")
      .attr("x", "-15%")
      .attr("y", "-25%")
      .attr("width", "130%")
      .attr("height", "150%");
    glow.append("feGaussianBlur").attr("stdDeviation", "3").attr("result", "coloredBlur");
    const feMerge = glow.append("feMerge");
    feMerge.append("feMergeNode").attr("in", "coloredBlur");
    feMerge.append("feMergeNode").attr("in", "SourceGraphic");

    // Intense sparkle bloom filter for traveling glitter orbs
    const sparkBloom = defs
      .append("filter")
      .attr("id", "sparkBloom")
      .attr("x", "-80%")
      .attr("y", "-80%")
      .attr("width", "260%")
      .attr("height", "260%");
    sparkBloom.append("feGaussianBlur").attr("stdDeviation", "2.8").attr("result", "blur");
    const sm = sparkBloom.append("feMerge");
    sm.append("feMergeNode").attr("in", "blur");
    sm.append("feMergeNode").attr("in", "SourceGraphic");

    // Radial gradient for luminous glitter particles
    const orbGrad = defs.append("radialGradient").attr("id", "glitterOrbGrad");
    orbGrad.append("stop").attr("offset", "0%").attr("stop-color", "#ffffff").attr("stop-opacity", 1);
    orbGrad.append("stop").attr("offset", "45%").attr("stop-color", "#f5d0fe").attr("stop-opacity", 0.9);
    orbGrad.append("stop").attr("offset", "100%").attr("stop-color", "#a855f7").attr("stop-opacity", 0);

    // Source block gradient
    const srcGrad = defs
      .append("linearGradient")
      .attr("id", "budgetSrcGrad")
      .attr("x1", "0%")
      .attr("y1", "0%")
      .attr("x2", "100%")
      .attr("y2", "0%");
    srcGrad.append("stop").attr("offset", "0%").attr("stop-color", "#24104f");
    srcGrad.append("stop").attr("offset", "100%").attr("stop-color", "#7c3aed");

    // Bridge gradient (Total Budget -> Hub)
    const bridgeGrad = defs
      .append("linearGradient")
      .attr("id", "bridgeGrad")
      .attr("x1", "0%")
      .attr("y1", "0%")
      .attr("x2", "100%")
      .attr("y2", "0%");
    bridgeGrad.append("stop").attr("offset", "0%").attr("stop-color", "#7c3aed").attr("stop-opacity", 0.9);
    bridgeGrad.append("stop").attr("offset", "100%").attr("stop-color", "#c084fc").attr("stop-opacity", 0.95);

    // Central hub gradient
    const hubGrad = defs
      .append("linearGradient")
      .attr("id", "hubBoxGrad")
      .attr("x1", "0%")
      .attr("y1", "0%")
      .attr("x2", "100%")
      .attr("y2", "100%");
    hubGrad.append("stop").attr("offset", "0%").attr("stop-color", "#f3e8ff");
    hubGrad.append("stop").attr("offset", "100%").attr("stop-color", "#a855f7");

    const centerY = height / 2;
    const srcX = 6;
    const srcW = 132;
    const srcH = 56;
    const srcY = centerY - srcH / 2;

    const hubSize = 50;
    const hubX = srcX + srcW + 16;
    const hubY = centerY - hubSize / 2;

    // Layer groups
    const ribbonLayer = svg.append("g").attr("class", "sankey-ribbons");
    const glitterLayer = svg.append("g").attr("class", "sankey-glitter");
    const nodeLayer = svg.append("g").attr("class", "sankey-nodes");

    // Helper to spawn glittering energy orbs traveling smoothly along a path
    function spawnGlitterStream(pathId, color, count, durSec, maxR) {
      for (let p = 0; p < count; p++) {
        const delay = -((durSec / count) * p);
        const orbGroup = glitterLayer.append("g").style("pointer-events", "none");

        // Soft colored aura halo
        const halo = orbGroup
          .append("circle")
          .attr("r", maxR * 2.1)
          .attr("fill", color || "#c084fc")
          .attr("fill-opacity", 0.45)
          .attr("filter", "url(#sparkBloom)");

        // Bright white-hot glittering core
        const core = orbGroup
          .append("circle")
          .attr("r", maxR)
          .attr("fill", "url(#glitterOrbGrad)")
          .attr("filter", "url(#sparkBloom)");

        // Twinkle pulse on core size
        core
          .append("animate")
          .attr("attributeName", "r")
          .attr("values", `${maxR * 0.6};${maxR * 1.35};${maxR * 0.6}`)
          .attr("dur", "0.9s")
          .attr("begin", `${delay}s`)
          .attr("repeatCount", "indefinite");

        halo
          .append("animate")
          .attr("attributeName", "opacity")
          .attr("values", "0.25;0.75;0.25")
          .attr("dur", "0.9s")
          .attr("begin", `${delay}s`)
          .attr("repeatCount", "indefinite");

        // Smooth travel along curve
        const motion = orbGroup
          .append("animateMotion")
          .attr("dur", `${durSec}s`)
          .attr("begin", `${delay}s`)
          .attr("repeatCount", "indefinite");
        motion.append("mpath").attr("href", `#${pathId}`);
      }
    }

    // Connecting power bridge (Total Budget -> Hub)
    const bridgeTopY = centerY - 18;
    const bridgeBotY = centerY + 18;
    ribbonLayer
      .append("path")
      .attr(
        "d",
        `M ${srcX + srcW - 2} ${bridgeTopY} L ${hubX + 2} ${bridgeTopY} L ${hubX + 2} ${bridgeBotY} L ${srcX + srcW - 2} ${bridgeBotY} Z`
      )
      .attr("fill", "url(#bridgeGrad)")
      .attr("filter", "url(#sankeyGlow)");

    // Hidden motion paths inside the power bridge + traveling glitter orbs
    [-8, 0, 8].forEach((dy, bIdx) => {
      const bPathId = `bridgeMotionPath-${bIdx}`;
      defs
        .append("path")
        .attr("id", bPathId)
        .attr("d", `M ${srcX + srcW - 2} ${centerY + dy} L ${hubX + 2} ${centerY + dy}`);
      spawnGlitterStream(bPathId, "#e9d5ff", 2, 1.1 + bIdx * 0.15, 2.2);
    });

    if (branches.length) {
      const startX = hubX + hubSize - 2;
      const endX = 434;
      const topPad = 24;
      const availH = height - topPad * 2;
      const stepY = branches.length > 1 ? availH / (branches.length - 1) : 0;

      const totalBranchAmt = branches.reduce((acc, b) => acc + Math.max(b.amount, 0), 0) || 1;
      const hubInnerSpan = hubSize - 10;

      const maxAmt = Math.max(...branches.map((b) => b.amount), 1);
      const sourceHeights = branches.map((b) => Math.max(3.5, (b.amount / totalBranchAmt) * hubInnerSpan));
      const scaleFactor = hubInnerSpan / sourceHeights.reduce((a, b) => a + b, 0);
      const normSourceHeights = sourceHeights.map((h) => h * scaleFactor);

      let cursorY = centerY - hubInnerSpan / 2;

      branches.forEach((b, idx) => {
        const syTop = cursorY;
        const syBot = cursorY + normSourceHeights[idx];
        cursorY = syBot;

        const targetCenterY = branches.length === 1 ? centerY : topPad + idx * stepY;
        const targetHalfH = Math.max(3, Math.min(11, (b.amount / maxAmt) * 9 + 2.5));
        const tyTop = targetCenterY - targetHalfH;
        const tyBot = targetCenterY + targetHalfH;

        const gradId = `flowGrad-${idx}`;
        const fGrad = defs
          .append("linearGradient")
          .attr("id", gradId)
          .attr("gradientUnits", "userSpaceOnUse")
          .attr("x1", startX)
          .attr("y1", (syTop + syBot) / 2)
          .attr("x2", endX)
          .attr("y2", targetCenterY);

        fGrad.append("stop").attr("offset", "0%").attr("stop-color", "#a855f7").attr("stop-opacity", 0.9);
        fGrad.append("stop").attr("offset", "40%").attr("stop-color", b.color || "#8b5cf6").attr("stop-opacity", 0.82);
        fGrad.append("stop").attr("offset", "100%").attr("stop-color", b.color || "#8b5cf6").attr("stop-opacity", 0.96);

        const cp1x = startX + (endX - startX) * 0.48;
        const cp2x = startX + (endX - startX) * 0.52;

        const ribbonD = [
          `M ${startX} ${syTop}`,
          `C ${cp1x} ${syTop}, ${cp2x} ${tyTop}, ${endX} ${tyTop}`,
          `L ${endX} ${tyBot}`,
          `C ${cp2x} ${tyBot}, ${cp1x} ${syBot}, ${startX} ${syBot}`,
          "Z",
        ].join(" ");

        ribbonLayer
          .append("path")
          .attr("d", ribbonD)
          .attr("fill", `url(#${gradId})`)
          .attr("filter", "url(#sankeyGlow)")
          .style("cursor", "pointer")
          .append("title")
          .text(
            `${b.name}: ${Currency.formatShort(b.amount)}${b.budget ? ` (Budget: ${Currency.formatShort(b.budget)})` : ""}`
          );

        // Curved motion paths for glittering power particles (center + subtle upper/lower shimmer)
        const syMid = (syTop + syBot) / 2;
        const splineId = `glitterSpline-${idx}`;
        defs
          .append("path")
          .attr("id", splineId)
          .attr("d", `M ${startX} ${syMid} C ${cp1x} ${syMid}, ${cp2x} ${targetCenterY}, ${endX} ${targetCenterY}`);

        // Bigger categories carry slightly faster/richer glitter streams
        const orbCount = targetHalfH >= 7 ? 4 : 3;
        const durSec = Math.max(1.8, 3.0 - (b.amount / maxAmt) * 0.9);
        const orbR = Math.max(1.8, Math.min(3.2, targetHalfH * 0.32));
        spawnGlitterStream(splineId, b.color || "#c084fc", orbCount, durSec, orbR);

        // Secondary offset micro-sparkle path for thicker ribbons
        if (targetHalfH >= 6) {
          const microId = `glitterMicro-${idx}`;
          defs
            .append("path")
            .attr("id", microId)
            .attr(
              "d",
              `M ${startX} ${syMid - 1.5} C ${cp1x} ${syMid - 2}, ${cp2x} ${targetCenterY + 2}, ${endX} ${targetCenterY + 1.5}`
            );
          spawnGlitterStream(microId, "#ffffff", 2, durSec * 1.25, 1.4);
        }

        // Right-side vertical colored bar marker
        const barH = Math.max(22, targetHalfH * 2 + 8);
        nodeLayer
          .append("rect")
          .attr("x", endX + 2)
          .attr("y", targetCenterY - barH / 2)
          .attr("width", 5)
          .attr("height", barH)
          .attr("rx", 2.5)
          .attr("fill", b.color || "#8b5cf6")
          .attr("filter", "url(#sankeyGlow)");

        // Category Name
        nodeLayer
          .append("text")
          .attr("x", endX + 14)
          .attr("y", targetCenterY - 2)
          .attr("fill", "#cbd5e1")
          .attr("font-size", "11px")
          .attr("font-weight", "500")
          .text(b.name.length > 14 ? b.name.slice(0, 13) + "…" : b.name);

        // Amount
        nodeLayer
          .append("text")
          .attr("x", endX + 14)
          .attr("y", targetCenterY + 13)
          .attr("fill", b.over_budget ? "#fb7185" : b.color || "#e9d5ff")
          .attr("font-size", "13px")
          .attr("font-weight", "700")
          .text(Currency.formatShort(b.amount));
      });
    } else {
      nodeLayer
        .append("text")
        .attr("x", hubX + hubSize + 36)
        .attr("y", centerY + 4)
        .attr("fill", "#94a3b8")
        .attr("font-size", "13px")
        .text("No category expenses for this period.");
    }

    // 1. Left Total Budget Source Block
    nodeLayer
      .append("rect")
      .attr("x", srcX)
      .attr("y", srcY)
      .attr("width", srcW)
      .attr("height", srcH)
      .attr("rx", 8)
      .attr("fill", "url(#budgetSrcGrad)")
      .attr("stroke", "rgba(192,132,252,0.55)")
      .attr("stroke-width", 1);

    nodeLayer
      .append("text")
      .attr("x", srcX + 12)
      .attr("y", srcY + 20)
      .attr("fill", "#e9d5ff")
      .attr("font-size", "11px")
      .attr("font-weight", "500")
      .text("Total Budget");

    nodeLayer
      .append("text")
      .attr("x", srcX + 12)
      .attr("y", srcY + 44)
      .attr("fill", "#ffffff")
      .attr("font-size", "20px")
      .attr("font-weight", "700")
      .text(Currency.formatShort(data.total_budget || 0));

    // 2. Central Square Budget Symbol with pulsing power aura
    const hubAura = nodeLayer
      .append("rect")
      .attr("x", hubX - 3)
      .attr("y", hubY - 3)
      .attr("width", hubSize + 6)
      .attr("height", hubSize + 6)
      .attr("rx", 11)
      .attr("fill", "none")
      .attr("stroke", "#e9d5ff")
      .attr("stroke-width", 1.5)
      .attr("opacity", 0.45)
      .attr("filter", "url(#sparkBloom)");

    hubAura
      .append("animate")
      .attr("attributeName", "opacity")
      .attr("values", "0.2;0.7;0.2")
      .attr("dur", "2s")
      .attr("repeatCount", "indefinite");

    nodeLayer
      .append("rect")
      .attr("x", hubX)
      .attr("y", hubY)
      .attr("width", hubSize)
      .attr("height", hubSize)
      .attr("rx", 9)
      .attr("fill", "url(#hubBoxGrad)")
      .attr("stroke", "rgba(255,255,255,0.35)")
      .attr("stroke-width", 1)
      .attr("filter", "url(#sankeyGlow)");

    const cx = hubX + hubSize / 2;
    const cy = hubY + hubSize / 2;
    const r = 11;
    for (let i = 0; i < 4; i++) {
      const angle = (i * Math.PI) / 4;
      nodeLayer
        .append("line")
        .attr("x1", cx - Math.cos(angle) * r)
        .attr("y1", cy - Math.sin(angle) * r)
        .attr("x2", cx + Math.cos(angle) * r)
        .attr("y2", cy + Math.sin(angle) * r)
        .attr("stroke", "#1e1b4b")
        .attr("stroke-width", 3)
        .attr("stroke-linecap", "round");
    }
  },
};
