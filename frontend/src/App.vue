<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">食品加工批次追溯台</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">食品车间围绕生产批次安排投料、杀菌与灌装，出厂放行要凭确认过的检验记录交接。</span>
      </header>
      <RouterView :key="$route.path" />
    </main>
  </div>
</template>

<script setup lang="ts">
const navItems = [{ label: "运营概览", path: "/" }, { label: "生产批次", path: "/batch" }, { label: "原料批次", path: "/material" }, { label: "投料记录", path: "/feed" }, { label: "杀菌记录", path: "/kill" }, { label: "灌装记录", path: "/fill" }, { label: "留样记录", path: "/retain" }, { label: "检验记录", path: "/inspect" }, { label: "出厂放行", path: "/release" }, { label: "发货交接", path: "/ship" }, { label: "生产线", path: "/line" }, { label: "清洗记录", path: "/clean" }, { label: "偏差处理", path: "/deviation" }, { label: "供应商", path: "/supplier" }, { label: "班次交接", path: "/shift" }, { label: "质量抽检", path: "/quality" }, { label: "批次报告", path: "/report" }, { label: "审计记录", path: "/audit" }, { label: "批次追溯", path: "/trace" }, { label: "召回单", path: "/recall" }, { label: "冷藏库", path: "/coldroom" }]
</script>
