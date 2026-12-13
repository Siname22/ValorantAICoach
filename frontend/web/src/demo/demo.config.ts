import { ApplicationConfig, provideZoneChangeDetection } from '@angular/core';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideRouter, withInMemoryScrolling } from '@angular/router';
import { DEMO_MODE, DEMO_RESET } from './demo-mode.token';
import { demoBlockAllHttpInterceptor } from './demo-network-block.interceptor';
import { demoRoutes } from './demo.routes';
import { SyntheticDemoApiService } from './synthetic-demo-api.service';

export const demoAppConfig: ApplicationConfig = {
  providers: [
    provideZoneChangeDetection({ eventCoalescing: true }),
    provideRouter(
      demoRoutes,
      withInMemoryScrolling({
        scrollPositionRestoration: 'enabled',
        anchorScrolling: 'enabled',
      })
    ),
    provideHttpClient(withInterceptors([demoBlockAllHttpInterceptor])),
    { provide: DEMO_MODE, useValue: true },
    SyntheticDemoApiService,
    {
      provide: DEMO_RESET,
      useFactory: (api: SyntheticDemoApiService) => () => api.reset(),
      deps: [SyntheticDemoApiService],
    },
  ],
};
