import { button, node, options, styleSettings } from './controls.js';

const fieldsFor = {
  add_external: ['name', 'host'],
  bind_managed: ['instance_id', 'name', 'host'],
  upgrade_to_managed: ['identifier', 'instance_id'],
  unbind_managed: ['identifier', 'host'],
  update: ['identifier', 'name', 'host'],
  delete: ['identifier'],
  purge: ['identifier'],
};
const split = value => value.split(/[\s,，]+/).filter(Boolean);

export function setupMonitor({ api, action, show }) {
  const $ = selector => document.querySelector(selector);
  const form = $('#monitor-server-form'), settings = $('#monitor-settings-form');
  const fields = form.elements;
  const shares = $('#monitor-shares'), extras = $('#monitor-extras');
  const refresh = $('#monitor-refresh');
  let readOnly = new Set();

  function changeAction() {
    const current = fields.action.value;
    const visible = fieldsFor[current];
    for (const key of ['identifier', 'instance_id', 'name', 'host']) {
      const control = fields[key];
      control.disabled = !visible.includes(key);
      control.closest('label').hidden = control.disabled;
      control.required = !control.disabled && (
        key === 'identifier' || key === 'instance_id' || current === 'add_external'
      );
    }
  }
  fields.action.onchange = changeAction;
  changeAction();

  function edit(scope, row, next) {
    form.reset();
    fields.scope_id.value = scope;
    fields.action.value = next;
    fields.identifier.value = row.id;
    if (next === 'update') {
      fields.name.value = row.name;
      fields.host.value = row.host;
    }
    changeAction();
    form.scrollIntoView({ block: 'nearest' });
    fields.action.focus();
  }

  function rule(parent, row = {}) {
    const isShare = parent === shares;
    const wrap = node('div', null, 'setting-group');
    function field(key, title, value = '') {
      const label = node('label', title);
      const input = node('input');
      input.name = key;
      if (typeof value === 'boolean') {
        input.type = 'checkbox';
        input.checked = value;
      } else {
        input.value = value;
        input.required = key === 'main_group_id';
      }
      label.append(input);
      wrap.append(label);
    }
    field('main_group_id', '主群', row.main_group_id);
    field('enabled', '启用规则', row.enabled ?? true);
    if (isShare) {
      field('child_group_ids', '子群', row.child_group_ids?.join(' '));
    } else {
      field('notify_player_changes_enabled', '发送玩家进出通报', row.notify_player_changes_enabled ?? true);
      field('notification_group_ids', '通报目标群', row.notification_group_ids?.join(' '));
      field('notification_server_ids', '通报服务器 ID', row.notification_server_ids?.join(' '));
    }
    wrap.append(button('移除', () => wrap.remove()));
    parent.append(wrap);
    styleSettings(wrap);
  }

  function ruleValues(parent) {
    return Array.from(parent.children, row => Object.fromEntries(
      Array.from(row.querySelectorAll('input'), input => [
        input.name, input.type === 'checkbox' ? input.checked
          : input.name.endsWith('_ids') ? split(input.value) : input.value.trim(),
      ]),
    ));
  }

  async function load({ config = true } = {}) {
    const data = await api('GET', 'monitor/overview');
    readOnly = new Set(data.read_only_scopes);
    $('#monitor-b-status').textContent = data.b_error || '已读取 B 端实例清单。';
    const select = fields.instance_id;
    options(select, [['', '请选择 B 实例'], ...data.b_instances.map(row => [
      row.instance, row.instance + (row.is_test ? '（测试服）' : ''),
    ])]);
    const scopes = $('#monitor-scopes');
    scopes.replaceChildren();
    const suggestions = new Set(Object.keys(data.scopes));
    for (const platform of data.platforms) suggestions.add(platform.id + ':GroupMessage:');
    $('#monitor-scope-options').replaceChildren(...Array.from(suggestions, value => {
      const item = node('option');
      item.value = value;
      return item;
    }));
    if (!Object.keys(data.scopes).length) scopes.append(node('p', '尚无服务器，请选择群并添加。'));
    for (const [scope, rows] of Object.entries(data.scopes)) {
      const group = node('div', null, 'sub-block');
      group.append(node('h4', scope + (readOnly.has(scope) ? '（共享子群，只读）' : '')));
      for (const row of rows) {
        const item = node('div');
        const type = row.source_kind === 'managed' ? '托管 · ' + row.managed_instance : '外置';
        item.append(node('p', `[${row.id}] ${row.name} · ${type} · ${row.host || '无公开地址'}${row.deleted_time == null ? '' : ' · 已归档'}`));
        const buttons = node('div', null, 'actions');
        const choices = row.deleted_time != null ? [['purge', '彻底删除']] : [
          ['update', '编辑'],
          row.source_kind === 'managed' ? ['unbind_managed', '解绑'] : ['upgrade_to_managed', '升级为托管服'],
          ['delete', '归档'], ['purge', '彻底删除'],
        ];
        if (!readOnly.has(scope)) {
          for (const [key, label] of choices) buttons.append(button(label, () => edit(scope, row, key)));
        }
        item.append(buttons);
        group.append(item);
      }
      scopes.append(group);
    }
    if (config) {
      shares.replaceChildren();
      extras.replaceChildren();
      for (const row of data.config.monitor_group_shares) rule(shares, row);
      for (const row of data.config.monitor_group_extras) rule(extras, row);
    }
  }

  form.onsubmit = event => {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    if (readOnly.has(body.scope_id.trim())) return show('共享子群只读，请到主群管理。', true);
    if (body.action === 'purge' && !window.confirm('彻底删除后无法恢复历史趋势，确定继续？')) return;
    if (body.action === 'unbind_managed' && !body.host) delete body.host;
    action(event.submitter, async () => {
      await api('POST', 'monitor/servers', body);
      await load({ config: false });
      show('服务器设置已更新。');
    });
  };
  settings.onsubmit = event => {
    event.preventDefault();
    action(event.submitter, async () => {
      await api('POST', 'monitor/settings', {
        monitor_group_shares: ruleValues(shares),
        monitor_group_extras: ruleValues(extras),
      });
      await load();
      show('监控设置已保存。');
    });
  };
  $('#monitor-add-share').onclick = () => rule(shares);
  $('#monitor-add-extra').onclick = () => rule(extras);
  refresh.onclick = () => action(refresh, () => load());
  function open() {
    if (location.hash === '#monitor') action(refresh, () => load());
  }
  window.addEventListener('hashchange', open);
  open();
}
