import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoScrollableTableDirective } from '../demo-scrollable-table.directive';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-matches',
  standalone: true,
  imports: [RouterLink, DemoScrollableTableDirective],
  templateUrl: './demo-matches.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoMatchesComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);
  readonly outcomeFilter = signal<'all' | 'Victory' | 'Defeat'>('all');

  readonly filteredMatches = computed(() => {
    const filter = this.outcomeFilter();
    const list = this.state.matches();
    return filter === 'all' ? list : list.filter((m) => m.result === filter);
  });
}
