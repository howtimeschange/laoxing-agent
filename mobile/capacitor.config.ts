import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.aegis.agent',
  appName: 'Aegis',
  webDir: '../web/dist',
  server: {
    androidScheme: 'https',
  },
};

export default config;
