import { bootstrapApplication } from '@angular/platform-browser';
import { demoAppConfig } from './demo/demo.config';
import { DemoRootComponent } from './demo/demo-root.component';

bootstrapApplication(DemoRootComponent, demoAppConfig).catch((error: unknown) =>
  console.error(error)
);
