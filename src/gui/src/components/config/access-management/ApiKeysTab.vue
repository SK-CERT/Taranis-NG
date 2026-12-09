<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ApiKeysPanel mode="admin" />
    </v-container>
</template>

<script setup lang="ts">
    import ApiKeysPanel from '@/components/common/api-keys/ApiKeysPanel.vue'
</script>
