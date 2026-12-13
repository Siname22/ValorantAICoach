import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoReportViewComponent } from '../demo-report-view.component';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-landing-page',
  standalone: true,
  imports: [RouterLink, DemoReportViewComponent],
  templateUrl: './landing-page.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LandingPageComponent {
  readonly i18n = inject(DemoLangService);
  private readonly state = inject(DemoStateService);
  readonly sampleFixture = computed(() => this.state.getSnapshot('a'));
}
