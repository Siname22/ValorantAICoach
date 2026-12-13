import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoReportViewComponent } from '../demo-report-view.component';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-reports',
  standalone: true,
  imports: [RouterLink, DemoReportViewComponent],
  templateUrl: './demo-reports.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoReportsComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  readonly abstentionCode = computed(() => {
    const sample = this.state.activeReport()?.payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const reason = (sample as Record<string, unknown>)['abstention_reason'];
    return typeof reason === 'string' ? reason : null;
  });

  onLoadReport(): void {
    void this.state.loadPrecomputedReport();
  }

  onReopenReport(): void {
    void this.state.reopenActiveReport();
  }
}
